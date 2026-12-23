import unittest
import json
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
import httpx

from scripts.evaluate_graph_answers import valid_judgement
from scripts.evaluate_graph_answers import run
from app.config import settings
from app.rag.llm_options import generation_options


class AnswerEvaluationTests(unittest.TestCase):
    def test_evaluation_continues_after_api_failure_and_resumes_only_missing_cases(self):
        verdict = dict(answer_correct=True,conditions_preserved=True,refusal_correct=False,
                       critical_error=False,reasoning="Supported.",claims=[])
        judged = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(verdict)))])
        request = httpx.Request("POST","http://test/api/chat")
        good = httpx.Response(200,request=request,json={"answer":"Answer [1]","sources":[
            {"source":"policy.md","evidence":"Evidence."}]})
        bad = httpx.Response(504,request=request,json={"code":"llm_timeout","attempts":3})
        client = Mock()
        client.__enter__ = Mock(return_value=client)
        client.__exit__ = Mock(return_value=False)
        client.get.return_value = httpx.Response(200,request=request,json={"status":"healthy"})
        client.post.side_effect = [bad,good]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root/"graph.db").write_bytes(b"fixed graph snapshot")
            output = root/"answers.json"
            with patch("scripts.evaluate_graph_answers.Neo4jStore.fingerprint",return_value="fixed-neo4j-revision"), \
                    patch("scripts.evaluate_graph_answers.httpx.Client",return_value=client), \
                    patch("scripts.evaluate_graph_answers.OpenAI"), \
                    patch("scripts.evaluate_graph_answers.complete",return_value=(judged,{})):
                first = run("http://test",output,limit=2,workers=1,judge_answers=True)
                self.assertEqual(first["status"],"partial")
                self.assertEqual(len(first["cases"]),1)
                self.assertEqual(first["failures"][0]["api_http_status"],504)
                self.assertEqual(first["failures"][0]["stage"],"chat")
                client.post.reset_mock()
                client.post.side_effect = [good]
                second = run("http://test",output,limit=2,workers=1,judge_answers=True)
                self.assertEqual(second["status"],"complete")
                self.assertEqual(second["resumed_cases"],1)
                self.assertEqual(second["metrics"]["cases_completed"],2)
                client.post.assert_called_once()
                client.post.reset_mock()
                client.post.side_effect = [good,good]
                with patch("scripts.evaluate_graph_answers.OpenAI") as constructor, \
                        patch("scripts.evaluate_graph_answers.complete") as judge:
                    collected = run("http://test",root/"review.json",limit=2,workers=1)
                constructor.assert_not_called()
                judge.assert_not_called()
                self.assertEqual(collected["status"],"collected")
                self.assertEqual(collected["metrics"]["semantic_review"],"pending_codex_review")
                self.assertTrue(all(case["verdict"] is None for case in collected["cases"]))
                self.assertNotIn("correct_answers",collected["metrics"])

    def test_gemini_3_uses_supported_reasoning_without_changing_other_providers(self):
        self.assertEqual(generation_options("https://generativelanguage.googleapis.com/v1beta/openai/",
                                            "gemini-3.8-flash", .2), {"reasoning_effort":"low"})
        self.assertEqual(generation_options("http://localhost:8000/v1", "hr-qwen3-4b", .2), {"temperature":.2})

    def test_judge_cannot_replace_failure_with_strings_or_invented_scores(self):
        valid = dict(answer_correct=True, conditions_preserved=True, refusal_correct=False,
                     critical_error=False, reasoning="Evidence supports the answer.", claims=[
                         dict(text="The limit is 2000.",citation_ids=[1],supported=True)])
        self.assertTrue(valid_judgement(valid)["answer_correct"])
        for patch in ({"answer_correct":"true"},{"claims":[{"text":"Claim","citation_ids":[True],"supported":True}]},
                      {"claims":[{"text":"Claim","citation_ids":[1],"supported":.9}]}):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                valid_judgement(valid | patch)
