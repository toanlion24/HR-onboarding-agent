import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app.rag.answer_checks import grounded_excerpt
from app.rag.evidence_selection import adjacent_facts, build_context, select_passages
from app.rag.models import GraphFact
from app.rag.service import HRKnowledgeBase


def fact(text, **fields):
    return GraphFact('Policy', 'INCLUDES', 'Benefit', 'benefits/policy.md', 'Policy includes benefit',
                     evidence=text, **fields)


class EvidenceSelectionTests(unittest.TestCase):
    def test_multiple_requested_facets_survive_beyond_two_quotes(self):
        fs = [fact(t) for t in ('Salary is reduced proportionately.',
              'Bonus is reduced proportionately.', 'Pension contributions also reduce.',
              'A trial period is a condition of the flexible working change.')]
        text, trace = grounded_excerpt(fs, 'Explain salary, bonus, pension and conditions for flexible working.', return_trace=True)
        for index, f in enumerate(fs, 1):
            self.assertIn(f.evidence, text)
            self.assertIn(f'[{index}]', text)
        self.assertEqual(trace['uncovered_facets'], [])

    def test_named_subject_does_not_use_other_benefits(self):
        fs = [fact('Employees receive a referral payment after 12 months.'),
              fact('Annual holiday entitlement is pro-rated on leaving.')]
        for question in ('Housing allowance of 1000 per month?', 'Có tài trợ học phí thạc sĩ không?'):
            text, trace = grounded_excerpt(fs, question, return_trace=True)
            self.assertTrue(trace['abstained'])
            self.assertNotIn('referral payment', text)
            context, _ = build_context(fs, question)
            self.assertEqual(context, '')

    def test_list_and_conditional_lead_in_are_not_detached(self):
        text = 'Work Ready\n\nOnly after completing probation:\n\n- Equipment may be purchased.\n- A receipt is required.'
        f = fact('Equipment may be purchased.', chunk_context=text)
        answer = grounded_excerpt([f], 'Work Ready equipment conditions?')
        self.assertIn('Only after completing probation:', answer)
        self.assertIn('A receipt is required.', answer)

    def test_context_deduplicates_chunks_without_renumbering_citations(self):
        text = 'Only after probation, employees may receive the travel loan.'
        a = fact('Employees may receive the travel loan.', chunk_id='same', chunk_context=text)
        b = replace(a, evidence='Only after probation.')
        context, trace = build_context([a, b])
        self.assertEqual(context.count('Surrounding source context'), 1)
        self.assertIn('[1] Fact:', context)
        self.assertIn('[2] Fact:', context)
        self.assertIn(text, context)
        self.assertEqual(trace['included_citation_ids'], [1, 2])
        context, trace = build_context([a, replace(b, version='v2')])
        self.assertEqual(trace['chunks'], 2)

    def test_context_and_excerpt_budgets_do_not_slice_source(self):
        f = fact('Equipment ' * 100, chunk_context='Only after probation. ' * 100)
        context, trace = build_context([f], max_chars=30)
        self.assertEqual(context, '')
        self.assertEqual(trace['budget_omitted_citation_ids'], [1])
        selected, _ = select_passages([f], max_chars=30)
        self.assertEqual(selected, [])

    def test_neighbours_are_bounded_pinned_reads_and_keep_original_ids(self):
        a = fact('Work Ready eligible equipment.', document_id='doc', chunk_id='c1', chunk_index=1)
        props = {'source_node': 'Work Ready', 'relation': 'EXCLUDES', 'target_node': 'Household items',
                 'chunk_id': 'c2', 'chunk_index': 2, 'evidence': 'The budget cannot cover household items.',
                 'qualifiers': '{}', 'review_status': 'type_checked'}
        query = Mock(return_value=[{'fact': props, 'source': a.source_doc, 'version': a.version,
                                   'content': 'Ineligible items: household furniture and utilities.'}])
        fs, trace = adjacent_facts([a], 'Work Ready eligible and ineligible items?', query=query)
        self.assertIs(fs[0], a)
        self.assertEqual(fs[1].chunk_id, 'c2')
        self.assertEqual(trace['added'][0]['citation_id'], 2)
        cypher = query.call_args.args[0]
        self.assertIn('scope:$scope', cypher)
        self.assertIn("d.status='approved'", cypher)
        self.assertIn("<>'quarantined'", cypher)
        self.assertIn('c.version=d.version', cypher)
        self.assertIn('effective_from', cypher)
        self.assertEqual(query.call_args.kwargs['limit'], 6)
        self.assertEqual(query.call_args.kwargs['seeds'][0]['document_id'], 'doc')

    def test_service_trace_preserves_pre_gate_output_and_selection_reason(self):
        f = fact('Employees have 12 days of annual leave.')
        kb = HRKnowledgeBase.__new__(HRKnowledgeBase)
        kb.client = Mock()
        kb.search_graph = Mock(return_value=[f])
        response = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='999 days [1]'))])
        with patch('app.rag.service.complete', return_value=(response, {})):
            result = kb.answer('How many annual leave days?')
        trace = result['retrieval']['answer_trace']
        self.assertEqual(trace['model_answer_before_checks'], '999 days [1]')
        self.assertIn('unsupported_number', trace['gate_reasons'])
        self.assertEqual(trace['fallback_reason'], 'answer_checks')
        self.assertTrue(trace['fallback_selection']['selected'])
        self.assertNotIn('999 days', result['answer'])

    def test_no_relevant_context_does_not_call_model(self):
        kb = HRKnowledgeBase.__new__(HRKnowledgeBase)
        kb.search_graph = Mock(return_value=[fact('Referral bonuses are paid after joining.')])
        with patch('app.rag.service.complete') as complete:
            result = kb.answer('Does the company fund tuition fees?')
        complete.assert_not_called()
        self.assertEqual(result['retrieval']['answer_trace']['fallback_reason'], 'no_relevant_context')
        self.assertEqual(result['sources'], [])


if __name__ == '__main__':
    unittest.main()
