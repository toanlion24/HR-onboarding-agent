"""Fallback renders admitted evidence; it never repeats lexical topic search."""
import ast
from dataclasses import replace
from pathlib import Path
import unittest

from app.rag import graph_search
from app.rag.answer_checks import grounded_excerpt, quoted_evidence_answer
from app.rag.conversation import can_resolve, contextual_query
from app.rag.evidence_selection import select_passages
from app.rag.models import GraphFact


def evidence(text, **kwargs):
    return GraphFact('Policy', 'REQUIRES', 'Condition', 'policy.md', 'Policy requires condition',
                     evidence=text, **kwargs)


class NoConceptFallbackTests(unittest.TestCase):
    def test_retired_search_vocabulary_and_rankers_are_removed(self):
        for name in ('CONCEPTS', 'concepts', 'match_strength', 'relation_preferences'):
            self.assertFalse(hasattr(graph_search, name), name)

    def test_runtime_has_no_hidden_concept_imports_or_calls(self):
        for path in (Path(__file__).resolve().parents[1] / 'app/rag').glob('*.py'):
            for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
                if isinstance(node, ast.ImportFrom):
                    self.assertFalse(any(n.name in {'CONCEPTS', 'concepts'} for n in node.names), str(path))
                if isinstance(node, ast.Name):
                    self.assertNotIn(node.id, {'CONCEPTS', 'concepts'}, str(path))

    def test_unseen_wording_preserves_retrieval_order_and_full_conditions(self):
        fs = [evidence('Only after probation.\n\nA receipt is required.', citation='[7]'),
              evidence('The benefit excludes household furniture.', citation='[3]')]
        a, trace = grounded_excerpt(fs, 'Tôi hỏi theo một cách hoàn toàn mới', return_trace=True)
        b = grounded_excerpt(fs, 'Completely different wording with no shared tokens')
        self.assertEqual(a, b)
        self.assertIn('Only after probation.', a)
        self.assertIn('A receipt is required.', a)
        self.assertLess(a.index('Only after probation.'), a.index(fs[1].evidence))
        self.assertIn('[7]', a)
        self.assertIn('[3]', a)
        self.assertEqual(trace['method'], 'retrieval_order_source_quotes')

    def test_same_chunk_is_quoted_once_with_surrounding_exception(self):
        source = 'Only after probation.\n\nEquipment may be purchased.\n\nPersonal items are excluded.'
        first = evidence('Equipment may be purchased.', chunk_context=source, chunk_id='c', citation='[4]')
        second = replace(first, evidence='Personal items are excluded.', citation='[8]')
        quote = quoted_evidence_answer([first, second], 'No matching terms')
        self.assertEqual(quote.count('Only after probation.'), 1)
        self.assertEqual(quote.count('Personal items are excluded.'), 1)
        self.assertIn('[4]', quote)
        self.assertNotIn('[8]', quote)

    def test_versions_are_not_deduplicated_together(self):
        f = evidence('Complete source condition.', version='1', citation='[1]')
        selected, _ = select_passages([f, replace(f, version='2', citation='[2]')])
        self.assertEqual([p.version for p in selected], ['1', '2'])

    def test_fallback_never_quotes_unapproved_or_quarantined_facts(self):
        f = evidence('Do not publish this source.')
        for invalid in (replace(f, status='draft'), replace(f, review_status='quarantined')):
            selected, trace = select_passages([invalid])
            self.assertEqual(selected, [])
            self.assertTrue(trace['abstained'])

    def test_budget_omits_whole_source_and_keeps_next_admitted_quote_id(self):
        large = evidence('Full condition. ' * 50, citation='[6]')
        small = evidence('Only after probation.', citation='[9]')
        selected, trace = select_passages([large, small], max_chars=30)
        self.assertEqual([(p.text, p.index) for p in selected], [(small.evidence, 9)])
        self.assertEqual(trace['budget_omitted_citation_ids'], [6])

    def test_unknown_policy_wording_can_use_dialogue_resolution(self):
        self.assertTrue(can_resolve('Tôi muốn hỏi về một quyền lợi chưa có trong từ điển', []))
        history = [{'role': 'user', 'content': 'An arbitrary benefit name'},
                   {'role': 'assistant', 'content': 'Invented amount 999'}]
        self.assertIn('An arbitrary benefit name', contextual_query('What if I work part time?', history))
        self.assertNotIn('999', contextual_query('What if I work part time?', history))
        new_subject = 'What about a completely different benefit?'
        self.assertEqual(contextual_query(new_subject, history), new_subject)
