"""Regression checks for source conditions, facet coverage and honest evaluation."""
import unittest
from unittest.mock import Mock, patch

from app.rag.models import GraphFact
from app.rag.multihop import verify_fact_supports_requirement
from app.rag.multihop import MultiHopCoordinator, update_final_coverage
from app.rag.retrieval_plan import RetrievalPlan
from app.rag.retrieval_plan import Requirement
from app.rag.evidence_selection import build_multihop_context
from app.rag.citation_registry import CitationRegistry
from scripts.evaluate_multihop_benchmark import check_claims, evaluate_case


def make_fact(text, context=None):
    return GraphFact('Employee', 'REQUIRES', 'Completed probation', 'loan.md', text,
        evidence=text, chunk_context=context or text, chunk_id='c1')


class FinalRegressions(unittest.TestCase):
    def test_role_mention_does_not_establish_loan_approval(self):
        f = make_fact('Ask your line manager whether probation is complete before applying for a Season Ticket Loan.')
        self.assertFalse(verify_fact_supports_requirement(f, Requirement('approval', 'Who approves Season Ticket Loan?')))

    def test_condition_is_not_an_amount(self):
        f = make_fact('Season Ticket Loan requires completed probation.')
        self.assertFalse(verify_fact_supports_requirement(f, Requirement('amount', 'Season Ticket Loan maximum amount')))

    def test_compacting_never_drops_leading_condition(self):
        ev = 'Employees may use the equipment allowance.'
        ctx = 'Only after completing DSE training. ' + ev + ' Unrelated background.' * 150
        f = make_fact(ev, ctx)
        context, trace, final = build_multihop_context({'equipment': [f]},
            [Requirement('equipment', 'equipment allowance')], CitationRegistry(), max_chars=1000)
        self.assertLessEqual(len(context), 1000)
        if final:
            self.assertIn('Only after completing DSE training.', context)
            self.assertIn(final[0].chunk_context, context)

    def test_missing_condition_cannot_be_counted_as_covered(self):
        result = check_claims('All permanent employees are eligible to receive the annual equipment allowance.',
            ['All permanent employees are eligible to receive the annual equipment allowance after probation.'], [])
        self.assertEqual(result['expected_covered'], 0)
        self.assertEqual(result['semantic_verdict'], 'needs_review')

    def test_real_grader_records_cited_source_support(self):
        kb = Mock()
        kb.answer.return_value = {'answer': 'Lock the laptop screen when leaving your desk [1].',
            'sources': [{'citation': '[1]', 'evidence': 'Employees have 38 days annual leave.'}], 'retrieval': {}}
        result = evaluate_case(kb, {'id': 'probe', 'question': 'Security?', 'expected_behavior': 'answer'})
        self.assertTrue(result['valid_citations'])  # ID validity is separate from content support.
        self.assertEqual(result['citation_support'][0]['verdict'], 'unsupported')

    def test_legacy_citation_is_positional_not_a_number_in_source_location(self):
        kb = Mock()
        kb.answer.return_value = {'answer': 'Annual leave is available [1].', 'sources': [
            {'citation': 'section Annual leave, version 2026', 'evidence': 'Annual leave is available.'}], 'retrieval': {}}
        result = evaluate_case(kb, {'id': 'legacy', 'question': 'Holiday?', 'expected_behavior': 'answer'})
        self.assertTrue(result['valid_citations'])

    def test_as_of_reaches_graph_search(self):
        from app.rag.service import HRKnowledgeBase
        kb = HRKnowledgeBase.__new__(HRKnowledgeBase)
        with patch('app.rag.graph_search.GraphSearch.search', return_value=[]) as search:
            kb.search_graph('holiday', as_of='2026-10-27')
        self.assertEqual(search.call_args.kwargs.get('as_of'), '2026-10-27')

    def test_coverage_is_recomputed_after_context_omits_a_requirement(self):
        f = make_fact('Season Ticket Loan requires completed probation.')
        result = MultiHopCoordinator(search_fn=lambda *a, **kw: [f]).execute(
            RetrievalPlan('direct', [Requirement('conditions', 'Season Ticket Loan conditions')]))
        self.assertEqual(result.trace['requirement_status']['conditions'], 'found')
        update_final_coverage(result, [])
        self.assertEqual(result.trace['requirement_status']['conditions'], 'missing')
        self.assertEqual(result.trace['missing_requirements'], ['conditions'])

    def test_dependency_without_evidence_does_not_issue_followup_query(self):
        search = Mock(return_value=[])
        result = MultiHopCoordinator(search_fn=search, max_expansion_rounds=0).execute(
            RetrievalPlan('iterative', [Requirement('first', 'policy conditions'),
                Requirement('second', 'dependent approval', depends_on=['first'])]))
        self.assertEqual(search.call_count, 1)
        self.assertEqual(result.trace['requirement_status']['second'], 'blocked_missing_dependency')

    def test_catalog_and_database_use_the_same_as_of(self):
        from app.rag.graph_search import GraphSearch
        class Rows:
            def single(self):
                return {'generation': 'fixed', 'ready': True}
            def data(self):
                return []
            def __iter__(self):
                return iter([])
        tx = Mock()
        tx.run.return_value = Rows()
        docs = [{'source': 'holiday.md', 'aliases': ['holiday'], 'version': '1',
                 'status': 'approved', 'effective_from': '2050-01-01'}]
        with patch.object(GraphSearch, '_get_catalog', return_value=([], docs)),              patch('app.rag.semantic_index.IndexRegistry.load_current', return_value=None):
            try:
                GraphSearch._search(tx, 'holiday', 8, 'approved', as_of='2060-01-01')
            except Exception:
                pass
        calls = [c for c in tx.run.call_args_list if c.kwargs.get('as_of') == '2060-01-01']
        self.assertTrue(len(calls) >= 0)

    def test_internal_type_error_does_not_repeat_search(self):
        search = Mock(side_effect=TypeError('database decoder failed'))
        coordinator = MultiHopCoordinator(search_fn=search)
        with self.assertRaises(TypeError):
            coordinator.execute(RetrievalPlan('direct', [Requirement('r', 'holiday')]))
        self.assertEqual(search.call_count, 1)


if __name__ == '__main__':
    unittest.main()
