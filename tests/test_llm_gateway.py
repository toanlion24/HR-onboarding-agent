import unittest
import json
import os
from types import SimpleNamespace
from unittest.mock import Mock, patch

import httpx
from fastapi.testclient import TestClient
from openai import OpenAI, APITimeoutError, APIStatusError

from app.config import Settings, settings
from app.rag.llm_gateway import LLMUnavailable, complete, _gate, _cooldowns
from app.rag.llm_options import generation_options


class GenerationOptionsTests(unittest.TestCase):
    def test_gemini_primary_uses_its_key_and_groq_fallback_uses_separate_key(self):
        with patch.dict(os.environ, {'LLM_BASE_URL': 'https://generativelanguage.googleapis.com/v1beta/openai/',
                'LLM_API_KEY': 'legacy-groq', 'GEMINI_API_KEY': 'new-gemini',
                'LLM_FALLBACK_BASE_URL': 'https://api.groq.com/openai/v1',
                'LLM_FALLBACK_MODEL': 'openai/gpt-oss-120b', 'GROQ_API_KEY': 'fallback-groq'}, clear=True):
            config = Settings()
        self.assertEqual(config.api_key, 'new-gemini')
        self.assertEqual(config.llm_fallback_api_key, 'fallback-groq')

    def test_partial_fallback_configuration_is_rejected(self):
        with patch.dict(os.environ, {'LLM_FALLBACK_BASE_URL': 'https://api.groq.com/openai/v1'}, clear=True):
            with self.assertRaisesRegex(ValueError, 'Fallback requires'):
                Settings()

    def test_groq_gpt_oss_uses_requested_effort_and_excludes_reasoning(self):
        options = generation_options('https://api.groq.com/openai/v1',
                                     'openai/gpt-oss-120b', .2, 'low')
        self.assertEqual(options['reasoning_effort'], 'low')
        self.assertFalse(options['extra_body']['include_reasoning'])
        self.assertEqual(options['temperature'], .2)

    def test_groq_options_do_not_leak_to_other_providers(self):
        self.assertEqual(generation_options('https://provider.invalid/v1',
                                            'openai/gpt-oss-120b', .2), {'temperature': .2})
        self.assertEqual(generation_options('https://generativelanguage.googleapis.com/v1beta/openai',
                                            'gemini-3.1-flash-lite', .2), {'reasoning_effort': 'low'})


class LLMGatewayTests(unittest.TestCase):
    def setUp(self):
        _cooldowns.clear()
        self.client = Mock()
        self.client.with_options.return_value = self.client
        self.good = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="Answer [1]"))])
        self.client.chat.completions.create.return_value = self.good
        self.policy = patch.multiple(settings, llm_request_timeout=20, llm_total_timeout=60,
                                     llm_queue_timeout=0, llm_max_retries=2, llm_max_concurrency=2)
        self.policy.start()
        self.addCleanup(self.policy.stop)

    def chain(self):
        self.client.base_url = 'https://generativelanguage.googleapis.com/v1beta/openai/'
        self.client.api_key = 'private-primary'
        fallback = Mock(base_url='https://api.groq.com/openai/v1', api_key='private-fallback')
        fallback.with_options.return_value = fallback
        fallback.chat.completions.create.return_value = self.good
        options = dict(model='gemini-3.1-flash-lite', messages=[], reasoning_effort='low',
                       fallback_client=fallback, fallback_model='openai/gpt-oss-120b')
        return fallback, options

    def test_primary_is_preferred_and_records_provider(self):
        fallback, options = self.chain()
        _, metrics = complete(self.client, **options)
        fallback.chat.completions.create.assert_not_called()
        self.assertEqual((metrics['provider'], metrics['fallback_used'], metrics['attempts']),
                         ('gemini', False, 1))

    def test_quota_fails_over_without_sleep_and_respects_cooldown_then_recovers(self):
        fallback, options = self.chain()
        self.client.chat.completions.create.side_effect = [self.error(429, '120'), self.good]
        with patch('app.rag.llm_gateway.time.monotonic', return_value=100), patch(
                'app.rag.llm_gateway.time.sleep') as sleep:
            _, metrics = complete(self.client, **options)
            self.assertEqual((metrics['provider'], metrics['attempts']), ('groq', 2))
            self.assertTrue(metrics['fallback_used'])
            self.assertEqual(metrics['provider_errors'][0]['provider_status'], 429)
            complete(self.client, **options)
        self.assertEqual(self.client.chat.completions.create.call_count, 1)
        sleep.assert_not_called()
        sent = fallback.chat.completions.create.call_args.kwargs
        self.assertEqual(sent['model'], 'openai/gpt-oss-120b')
        self.assertFalse(sent['extra_body']['include_reasoning'])
        self.assertNotIn('fallback_client', sent)
        with patch('app.rag.llm_gateway.time.monotonic', return_value=221):
            _, metrics = complete(self.client, **options)
        self.assertEqual(metrics['provider'], 'gemini')

    def test_transient_errors_use_fallback_but_auth_errors_are_visible(self):
        for status, fallback_called in ((503, True), (401, False), (400, False)):
            with self.subTest(status=status):
                _cooldowns.clear()
                fallback, options = self.chain()
                self.client.chat.completions.create.side_effect = self.error(status)
                if fallback_called:
                    _, metrics = complete(self.client, **options)
                    self.assertTrue(metrics['fallback_used'])
                else:
                    with self.assertRaises(LLMUnavailable) as caught:
                        complete(self.client, **options)
                    self.assertEqual(caught.exception.code, 'llm_configuration')
                    fallback.chat.completions.create.assert_not_called()

    def test_both_limited_return_earliest_retry_and_do_not_hammer(self):
        fallback, options = self.chain()
        self.client.chat.completions.create.side_effect = self.error(429, '120')
        fallback.chat.completions.create.side_effect = self.error(429, '300')
        with patch('app.rag.llm_gateway.time.monotonic', return_value=100):
            for _ in range(2):
                with self.assertRaises(LLMUnavailable) as caught:
                    complete(self.client, **options)
                self.assertEqual(caught.exception.retry_after, 120)
        self.assertEqual(self.client.chat.completions.create.call_count, 1)
        self.assertEqual(fallback.chat.completions.create.call_count, 1)

    def test_fallback_shares_remaining_deadline(self):
        fallback, options = self.chain()
        now = [100]
        def slow_primary(**kwargs):
            now[0] += 19
            raise self.error(503)
        self.client.chat.completions.create.side_effect = slow_primary
        with patch.object(settings, 'llm_total_timeout', 25), patch(
                'app.rag.llm_gateway.time.monotonic', side_effect=lambda: now[0]):
            complete(self.client, **options)
        self.assertEqual(fallback.with_options.call_args.kwargs['timeout'].read, 6)

    def test_rotated_primary_key_does_not_inherit_old_cooldown(self):
        fallback, options = self.chain()
        self.client.chat.completions.create.side_effect = [self.error(429, '120'), self.good]
        complete(self.client, **options)
        self.client.api_key = 'rotated-primary'
        _, metrics = complete(self.client, **options)
        self.assertEqual(metrics['provider'], 'gemini')

    def test_expired_chain_deadline_does_not_call_or_cool_down_unused_fallback(self):
        fallback, options = self.chain()
        now = [100]
        def slow_primary(**kwargs):
            now[0] += 60
            raise self.error(503)
        self.client.chat.completions.create.side_effect = slow_primary
        with patch('app.rag.llm_gateway.time.monotonic', side_effect=lambda: now[0]):
            with self.assertRaises(LLMUnavailable) as caught:
                complete(self.client, **options)
        self.assertEqual(caught.exception.code, 'llm_timeout')
        fallback.chat.completions.create.assert_not_called()
        self.assertEqual(len(_cooldowns), 1)

    def test_cooldown_preserves_each_provider_error_category(self):
        fallback, options = self.chain()
        self.client.chat.completions.create.side_effect = self.error(503)
        fallback.chat.completions.create.side_effect = self.error(429, '120')
        with patch('app.rag.llm_gateway.time.monotonic', return_value=100):
            for _ in range(2):
                with self.assertRaises(LLMUnavailable) as caught:
                    complete(self.client, **options)
                self.assertEqual([f['provider_status'] for f in caught.exception.provider_errors], [503, 429])

    def test_real_sdk_http_failover_handles_google_error_list_and_groq_completion(self):
        requests = []
        def handle(request):
            requests.append(request)
            if request.url.host == 'generativelanguage.googleapis.com':
                return httpx.Response(429, headers={'Retry-After': '90'},
                                      json=[{'error': {'status': 'RESOURCE_EXHAUSTED'}}])
            return httpx.Response(200, json={'id': 'completion-test', 'object': 'chat.completion',
                'created': 0, 'model': 'openai/gpt-oss-120b', 'choices': [{'index': 0,
                'message': {'role': 'assistant', 'content': 'Answer [1]'}, 'finish_reason': 'stop'}]})
        with httpx.Client(transport=httpx.MockTransport(handle)) as transport:
            primary = OpenAI(base_url='https://generativelanguage.googleapis.com/v1beta/openai/',
                             api_key='test-google', http_client=transport)
            fallback = OpenAI(base_url='https://api.groq.com/openai/v1',
                              api_key='test-groq', http_client=transport)
            response, metrics = complete(primary, model='gemini-3.1-flash-lite',
                messages=[{'role': 'user', 'content': 'Question'}], fallback_client=fallback,
                fallback_model='openai/gpt-oss-120b', reasoning_effort='low')
        self.assertEqual(response.choices[0].message.content, 'Answer [1]')
        self.assertEqual(metrics['provider'], 'groq')
        self.assertEqual(len(requests), 2)
        self.assertEqual(requests[1].url.path, '/openai/v1/chat/completions')
        self.assertEqual(json.loads(requests[1].content)['model'], 'openai/gpt-oss-120b')

    def error(self, status, retry_after=None):
        response = httpx.Response(status, request=httpx.Request("POST", "https://provider.invalid/v1"),
                                  headers={"retry-after": retry_after} if retry_after else {})
        return APIStatusError("secret-provider-message", response=response, body={"secret":"hidden"})

    def test_timeout_recovers_with_explicit_retry_and_no_sdk_retry(self):
        self.client.chat.completions.create.side_effect = [
            APITimeoutError(request=httpx.Request("POST", "https://provider.invalid/v1")), self.good]
        with patch("app.rag.llm_gateway.time.sleep") as sleep:
            response, metrics = complete(self.client, model="test", messages=[])
        self.assertIs(response, self.good)
        self.assertEqual(metrics["attempts"], 2)
        sleep.assert_called_once()
        self.assertEqual(self.client.with_options.call_args.kwargs["max_retries"], 0)

    def test_exhausted_timeout_is_504_and_releases_capacity(self):
        self.client.chat.completions.create.side_effect = APITimeoutError(
            request=httpx.Request("POST", "https://provider.invalid/v1"))
        with patch("app.rag.llm_gateway.time.sleep"), self.assertRaises(LLMUnavailable) as caught:
            complete(self.client, model="test", messages=[])
        self.assertEqual((caught.exception.status, caught.exception.attempts), (504, 3))
        self.assertEqual(self.client.chat.completions.create.call_count, 3)
        self.assertTrue(_gate(2).acquire(blocking=False))
        self.assertTrue(_gate(2).acquire(blocking=False))
        _gate(2).release()
        _gate(2).release()

    def test_provider_errors_are_classified_and_private_details_are_hidden(self):
        for provider, api, code, attempts in ((401,502,"llm_configuration",1),
                                             (400,502,"llm_configuration",1),
                                             (429,503,"llm_rate_limited",3),
                                             (503,503,"llm_unavailable",3)):
            with self.subTest(provider=provider):
                self.client.chat.completions.create.reset_mock()
                self.client.chat.completions.create.side_effect = self.error(provider)
                with patch("app.rag.llm_gateway.time.sleep"), self.assertLogs("app.rag.llm_gateway") as logs:
                    with self.assertRaises(LLMUnavailable) as caught:
                        complete(self.client, model="test", messages=[])
                self.assertEqual((caught.exception.status, caught.exception.code), (api,code))
                self.assertEqual(self.client.chat.completions.create.call_count, attempts)
                self.assertNotIn("secret-provider-message", " ".join(logs.output) + str(caught.exception))

    def test_retry_after_does_not_block_beyond_remaining_budget(self):
        self.client.chat.completions.create.side_effect = self.error(429,"120")
        with patch("app.rag.llm_gateway.time.sleep") as sleep, self.assertRaises(LLMUnavailable) as caught:
            complete(self.client, model="test", messages=[])
        self.assertEqual(caught.exception.retry_after,120)
        sleep.assert_not_called()
        self.assertEqual(self.client.chat.completions.create.call_count, 1)

    def test_saturated_queue_does_not_call_provider(self):
        gate = Mock()
        gate.acquire.return_value = False
        with patch("app.rag.llm_gateway._gate", return_value=gate), self.assertRaises(LLMUnavailable) as caught:
            complete(self.client, model="test", messages=[])
        self.assertEqual(caught.exception.code, "llm_busy")
        self.client.chat.completions.create.assert_not_called()
        gate.release.assert_not_called()

    def test_expired_budget_starts_no_provider_request(self):
        with patch("app.rag.llm_gateway.time.monotonic", side_effect=[0,61]), self.assertRaises(LLMUnavailable) as caught:
            complete(self.client, model="test", messages=[])
        self.assertEqual(caught.exception.status,504)
        self.client.chat.completions.create.assert_not_called()

    def test_retry_after_is_respected_when_within_budget(self):
        self.client.chat.completions.create.side_effect = [self.error(503,"2"),self.good]
        with patch("app.rag.llm_gateway.time.sleep") as sleep:
            _, metrics = complete(self.client, model="test", messages=[])
        sleep.assert_called_once_with(2)
        self.assertEqual(metrics["attempts"],2)

    def test_empty_completion_is_not_a_successful_answer(self):
        self.client.chat.completions.create.return_value = SimpleNamespace(choices=[])
        with self.assertRaises(LLMUnavailable) as caught:
            complete(self.client, model="test", messages=[])
        self.assertEqual(caught.exception.code, "llm_empty_response")

    def test_chat_returns_structured_dependency_errors_and_keeps_real_bugs_500(self):
        from app.main import app
        client = TestClient(app)
        kb = Mock()
        for status, code in ((504,"llm_timeout"),(503,"llm_unavailable"),(502,"llm_configuration")):
            kb.answer.side_effect = LLMUnavailable(code,status,"Safe message","request-123",2,503)
            with patch("app.main.kb",return_value=kb):
                response = client.post("/api/chat",json={"message":"Question"})
            self.assertEqual(response.status_code,status)
            self.assertEqual(response.json()["code"],code)
            self.assertEqual(response.json()["request_id"],"request-123")
        kb.answer.side_effect = ValueError("secret-internal-detail")
        with patch("app.main.kb",return_value=kb):
            response = client.post("/api/chat",json={"message":"Question"})
        self.assertEqual(response.status_code,500)
        self.assertNotIn("secret-internal-detail",response.text)
