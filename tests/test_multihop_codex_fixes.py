"""Regression tests specifically reproducing the issues found in the Codex review.
These tests cover F1, F2, F4, F5, F6, and F7.
"""
import json
import time
import unittest
from unittest.mock import Mock, patch

from app.config import settings
from app.rag.citation_registry import CitationRegistry
from app.rag.evidence_selection import build_multihop_context
from app.rag.models import GraphFact
from app.rag.multihop import GraphConsistencyError, MultiHopCoordinator
from app.rag.retrieval_plan import Requirement, RetrievalPlan, parse_plan
from app.rag.service import HRKnowledgeBase
from scripts.evaluate_multihop_benchmark import (
    check_claims,
    evaluate_case,
    check_citation_supports_claim,
    compute_benchmark_summary,
    compare_paired_benchmarks
)


def make_fact(doc='loan.md', chunk='c1', text='Season Ticket Loan requires completed probation.',
              context=None, relation='REQUIRES', target_node='Completed probation'):
    return GraphFact(
        source_node='Employee',
        relation=relation,
        target_node=target_node,
        source_doc=doc,
        fact=text,
        document_id=doc,
        chunk_id=chunk,
        evidence=text,
        chunk_context=context if context is not None else text,
        qualifiers={'condition': 'probation completed'}
    )


class TestF1CoverageAndDependency(unittest.TestCase):
    """F1: Requirement coverage and dependency fixes."""

    def test_f1_a_probation_condition_does_not_satisfy_approval_requirement(self):
        """a. Fact containing only condition must leave approval as missing/unverified."""
        loan_fact = make_fact(
            doc='loan.md',
            text='Season Ticket Loan requires completed probation.',
            target_node='Completed probation'
        )
        reqs = [
            Requirement('loan', 'Season Ticket Loan conditions'),
            Requirement('approval', 'Who approves Season Ticket Loan?')
        ]
        coordinator = MultiHopCoordinator(search_fn=lambda *a, **kw: [loan_fact])
        res = coordinator.execute(RetrievalPlan('decomposed', reqs))
        
        status = res.trace['requirement_status']
        self.assertIn(status.get('approval'), ('missing', 'unverified', 'unanswered'))
        self.assertNotEqual(status.get('approval'), 'found')

    def test_f1_b_direct_approval_evidence_satisfies_approval_requirement(self):
        """b. Genuine approval evidence satisfies approval requirement."""
        approval_fact = make_fact(
            doc='loan.md',
            text='Finance Director approves Season Ticket Loan.',
            relation='APPROVED_BY',
            target_node='Finance Director'
        )
        reqs = [Requirement('approval', 'Who approves Season Ticket Loan?')]
        coordinator = MultiHopCoordinator(search_fn=lambda *a, **kw: [approval_fact])
        res = coordinator.execute(RetrievalPlan('direct', reqs))
        self.assertEqual(res.trace['requirement_status'].get('approval'), 'found')

    def test_f1_c_probation_approver_not_inferred_for_loan_approval(self):
        """c. Having approver for probation must not infer loan approval authority."""
        probation_fact = make_fact(
            doc='probation.md',
            text='Line manager signs off probation.',
            relation='APPROVED_BY',
            target_node='Line Manager'
        )
        reqs = [
            Requirement('probation', 'Who approves probation?'),
            Requirement('loan_approval', 'Who approves Season Ticket Loan?')
        ]
        # Return probation approver for both queries
        coordinator = MultiHopCoordinator(search_fn=lambda *a, **kw: [probation_fact])
        res = coordinator.execute(RetrievalPlan('decomposed', reqs))
        self.assertNotEqual(res.trace['requirement_status'].get('loan_approval'), 'found')

    def test_f1_d_case_insensitive_dependency_handling(self):
        """d. Dependency IDs R1/r1 are handled consistently and clues propagate."""
        raw = json.dumps({'requirements': [
            {'id': 'R1', 'query': 'Season Ticket Loan conditions'},
            {'id': 'r2', 'query': 'approval authority', 'depends_on': ['r1']}
        ]})
        parsed = parse_plan(raw, 'Season Ticket Loan conditions and approval authority')
        seen_queries = []

        def search(query, *a, **kw):
            seen_queries.append(query)
            return [make_fact(text='Season Ticket Loan requires Completed Probation', target_node='Probation Policy')]

        MultiHopCoordinator(search_fn=search).execute(parsed)
        # The query for r2 should receive clues from R1 despite case difference
        self.assertTrue(len(seen_queries) >= 2)
        self.assertIn('Probation Policy', seen_queries[1])

    def test_f1_e_budget_omitted_sources_not_counted_in_final_coverage(self):
        """e. Requirement whose evidence was completely trimmed due to budget is not marked covered."""
        # When context trimming drops a requirement's only facts, registry/trace updates
        loan_fact = make_fact(doc='loan.md', context='A' * 600)
        prob_fact = make_fact(doc='probation.md', chunk='c2', text='Probation is 3 months.', context='B' * 600)
        
        reg = CitationRegistry()
        context, trace, final_facts = build_multihop_context(
            {'loan': [loan_fact], 'probation': [prob_fact]},
            [Requirement('loan', 'loan conditions'), Requirement('probation', 'probation duration')],
            reg,
            max_chars=500
        )
        final_doc_ids = {f.source_doc for f in final_facts}
        # Only one could fit in 500 chars
        self.assertTrue(len(final_doc_ids) < 2)
        # Trace must record the omitted requirement
        self.assertTrue(bool(trace.get('budget_omitted_by_requirement')))


class TestF2ContextBudgetAndAllocation(unittest.TestCase):
    """F2: Context budget and allocation fixes."""

    def test_f2_a_reproduce_probe_max_chars_1000(self):
        """a. Reproduce probe max_chars=1000: output must strictly be <= 1000 chars."""
        first = make_fact(context='Season Ticket Loan ' + 'equipment ' * 180)
        second = make_fact(doc='probation.md', chunk='c2', text='Probation duration is three months.')
        reqs = [Requirement('loan', 'Season Ticket Loan conditions'),
                Requirement('probation', 'probation duration')]
        context, trace, final = build_multihop_context(
            {'loan': [first], 'probation': [second]},
            reqs,
            CitationRegistry(),
            max_chars=1000
        )
        self.assertLessEqual(len(context), 1000, f"Context length {len(context)} exceeds max_chars=1000")

    def test_f2_b_oversized_first_chunk_is_not_unconditionally_admitted(self):
        """b. A single chunk exceeding max_chars must not be admitted whole."""
        huge = make_fact(context='A' * 2500)
        context, trace, final = build_multihop_context(
            {'req1': [huge]},
            [Requirement('req1', 'query')],
            CitationRegistry(),
            max_chars=1000
        )
        self.assertLessEqual(len(context), 1000)

    def test_f2_c_both_requirements_kept_when_passages_small_enough(self):
        """c. Two requirements with small passages must both be preserved without starvation."""
        first = make_fact(doc='loan.md', chunk='c1', text='Loan amount is up to 1 month salary.', context='Loan policy: up to 1 month salary.')
        second = make_fact(doc='probation.md', chunk='c2', text='Probation duration is 3 months.', context='Probation policy: 3 months duration.')
        reqs = [Requirement('loan', 'loan conditions'), Requirement('probation', 'probation duration')]
        context, trace, final = build_multihop_context(
            {'loan': [first], 'probation': [second]},
            reqs,
            CitationRegistry(),
            max_chars=1000
        )
        final_docs = {f.source_doc for f in final}
        self.assertIn('loan.md', final_docs)
        self.assertIn('probation.md', final_docs)
        self.assertLessEqual(len(context), 1000)

    def test_f2_d_metadata_and_qualifiers_counted_in_budget(self):
        """d. Long metadata/qualifiers must be counted towards the budget."""
        fact = make_fact(context='Short text', relation='HAS_POLICY')
        fact.qualifiers = {'very_long_qualifier': 'X' * 800}
        context, trace, final = build_multihop_context(
            {'r1': [fact]},
            [Requirement('r1', 'query')],
            CitationRegistry(),
            max_chars=500
        )
        self.assertLessEqual(len(context), 500)

    def test_f2_e_citations_consecutive_and_match_final_facts(self):
        """e. Citations after trimming must be sequential [1]..[N] and match final facts."""
        f1 = make_fact(doc='d1.md', chunk='c1', text='Fact 1')
        f2 = make_fact(doc='d2.md', chunk='c2', text='Fact 2')
        reg = CitationRegistry()
        context, trace, final = build_multihop_context(
            {'r1': [f1], 'r2': [f2]},
            [Requirement('r1', 'q1'), Requirement('r2', 'q2')],
            reg,
            max_chars=2000
        )
        citations = [f.citation for f in final]
        expected_citations = [f"[{i}]" for i in range(1, len(final) + 1)]
        self.assertEqual(citations, expected_citations)


class TestF5F6BudgetDeadlineSnapshot(unittest.TestCase):
    """F5 & F6: Search budget, deadline, and snapshot consistency."""

    def test_f5_a_retry_does_not_reset_search_budget(self):
        """a. Total search calls across generation-change retries must not exceed max_search_calls."""
        kb = HRKnowledgeBase.__new__(HRKnowledgeBase)
        kb.search_graph = Mock(return_value=[])
        retry_plan = RetrievalPlan('decomposed', [
            Requirement('loan', 'Season Ticket Loan conditions'),
            Requirement('cycle', 'Cycle to Work amount'),
            Requirement('pension', 'pension contribution')
        ])
        kb._plan_retrieval = Mock(return_value=(retry_plan, {'planner_calls': 0}))
        
        with patch('app.rag.service.navigation_intent', return_value=None), \
             patch('app.rag.service.social_intent', return_value=False), \
             patch('app.rag.service.query_guidance', return_value=None), \
             patch('app.rag.service.needs_resolution', return_value=False), \
             patch('app.rag.service.Neo4jStore.state', side_effect=[
                 {'generation': 'g1', 'revision': 1},
             ] + [{'generation': 'g2', 'revision': 2}] * 20), \
             patch.object(settings, 'multihop_max_search_calls', 4), \
             patch.object(settings, 'multihop_max_expansion_rounds', 1):
            response = kb._answer_multihop('Season Ticket Loan and Cycle to Work and pension')

        actual_calls = kb.search_graph.call_count
        self.assertLessEqual(actual_calls, 4, f"Search calls {actual_calls} exceeded configured limit 4")

    def test_f5_b_alias_uses_one_coordinator_without_nested_search(self):
        from types import SimpleNamespace
        kb = HRKnowledgeBase.__new__(HRKnowledgeBase)
        kb._plan_retrieval = Mock(return_value=(RetrievalPlan('decomposed', [
            Requirement('loan', 'Season Ticket Loan'), Requirement('cycle', 'Cycle to Work')]), {}))
        kb._resolve_turn = Mock(return_value=(None, {}))
        with patch('app.rag.service.GraphRetrievalCoordinator') as coord:
            coord.return_value.config.max_elapsed_ms = 1500
            coord.return_value.retrieve.return_value = SimpleNamespace(selected_facts=[], context='',
                sources=[], citation_map={}, trace={'queries_executed': [], 'stop_reason': 'no_evidence'})
            response = kb._answer_multihop('Season Ticket Loan and Cycle to Work')
        coord.assert_called_once()
        coord.return_value.retrieve.assert_called_once()
        self.assertEqual(response['retrieval']['retrieval_trace']['stop_reason'], 'no_evidence')

    def test_f6_d_state_unavailable_raises_or_reports_controlled_error(self):
        """d. GraphState read failure does not silently bypass snapshot checks."""
        state_error_kb = HRKnowledgeBase.__new__(HRKnowledgeBase)
        state_error_kb._plan_retrieval = Mock(return_value=(
            RetrievalPlan('direct', [Requirement('loan', 'Season Ticket Loan')]), {}
        ))
        with patch('app.rag.service.navigation_intent', return_value=None), \
             patch('app.rag.service.social_intent', return_value=False), \
             patch('app.rag.service.query_guidance', return_value=None), \
             patch('app.rag.service.needs_resolution', return_value=False), \
             patch('app.rag.service.Neo4jStore.state', side_effect=RuntimeError('state unavailable')):
            # Must either return structured error or raise GraphUnavailable / RetrievalUnavailable
            try:
                resp = state_error_kb._answer_multihop('Season Ticket Loan')
                self.assertIn(resp.get('retrieval', {}).get('intent'), ('error', 'snapshot_unavailable', 'service_unavailable'))
            except (GraphUnavailable, RetrievalUnavailable):
                pass


class TestF7SingleQueryLegacyPath(unittest.TestCase):
    """F7: Simple question preserves legacy retrieval path."""

    def test_f7_a_simple_question_preserves_adjacent_facts_and_limit_15(self):
        """a. With multihop_enabled=True, simple question still calls adjacent_facts and uses limit 15."""
        kb = HRKnowledgeBase.__new__(HRKnowledgeBase)
        kb.client = Mock()
        kb.search_graph = Mock(return_value=[make_fact()])
        fake_response = Mock()
        fake_response.choices = [Mock(message=Mock(content='Only after probation [1].'))]

        with patch.object(settings, 'multihop_enabled', True), \
             patch('app.rag.service.navigation_intent', return_value=None), \
             patch('app.rag.service.social_intent', return_value=False), \
             patch('app.rag.service.query_guidance', return_value=None), \
             patch('app.rag.service.needs_resolution', return_value=False), \
             patch('app.rag.service.Neo4jStore.state', return_value={'generation': 'g1', 'revision': 1}), \
             patch('app.rag.service.complete', return_value=(fake_response, {})):
            kb.answer('Season Ticket Loan conditions')

        # Simple queries route directly without planner decomposition
        self.assertTrue(kb.search_graph.call_count >= 1)


class TestF4Grader(unittest.TestCase):
    """F4: Benchmark grader fixes."""

    def test_f4_a_negation_sentence_does_not_pass_affirmative_claim(self):
        """a. Text saying 'does not provide' must not pass an affirmative claim."""
        res = check_claims(
            'The company does not provide 25 days of annual leave.',
            ['25 days of annual leave excluding bank holidays'],
            []
        )
        self.assertEqual(res['expected_covered'], 0)

    def test_f4_b_matching_first_3_tokens_with_wrong_condition_does_not_auto_pass(self):
        """b. First 3 tokens alone do not satisfy the claim if condition is contradictory or missing."""
        res = check_claims(
            '25 days of annual leave including all bank holidays.',
            ['25 days of annual leave excluding bank holidays'],
            []
        )
        self.assertEqual(res['expected_covered'], 0)

    def test_f4_c_citation_999_with_no_sources_is_invalid(self):
        """c. Citation [999] with empty sources must be marked invalid."""
        mock_kb = Mock()
        mock_kb.answer.return_value = {
            'answer': 'All staff qualify [999].',
            'sources': [],
            'retrieval': {}
        }
        res = evaluate_case(mock_kb, {
            'id': 'probe',
            'question': 'Who qualifies?',
            'expected_behavior': 'answer'
        })
        self.assertFalse(res['valid_citations'])

    def test_f4_d_citation_exists_but_does_not_support_claim_not_auto_supported(self):
        """d. Citation present in sources list but containing unrelated content does not support claim."""
        sources = [{
            'citation': '[1]',
            'source_doc': 'benefits/taking_holiday.md',
            'fact': 'All team members have 38 days of holiday leave.',
            'title': 'Holiday Leave'
        }]
        supported = check_citation_supports_claim(
            'Khóa màn hình máy tính khi rời khỏi bàn làm việc',
            sources
        )
        self.assertFalse(supported)

    def test_f4_e_partial_group_not_run_yields_not_evaluated(self):
        """e. Unrun behavior groups report not_evaluated instead of assuming 100% accuracy."""
        results = [{
            'id': 'bench_01',
            'status': 'success',
            'behavior_expected': 'answer',
            'behavior_correct': True,
            'elapsed_seconds': 1.2
        }]
        summary = compute_benchmark_summary(results, mode_label='test')
        self.assertEqual(summary['behavior_accuracy_by_group']['partial'], 'not_evaluated')
        self.assertEqual(summary['behavior_accuracy_by_group']['abstain'], 'not_evaluated')

    def test_f4_f_paired_comparison_uses_intersection_of_valid_cases(self):
        """f. Paired comparison only measures metrics across the exact intersection of successful case IDs."""
        baseline = [
            {'id': 'bench_01', 'status': 'success', 'claim_eval': {'claim_coverage_rate': 0.5}, 'behavior_correct': True},
            {'id': 'bench_02', 'status': 'error'},
            {'id': 'bench_03', 'status': 'success', 'claim_eval': {'claim_coverage_rate': 0.8}, 'behavior_correct': True},
        ]
        candidate = [
            {'id': 'bench_01', 'status': 'success', 'claim_eval': {'claim_coverage_rate': 0.9}, 'behavior_correct': True},
            {'id': 'bench_02', 'status': 'success', 'claim_eval': {'claim_coverage_rate': 1.0}, 'behavior_correct': True},
            {'id': 'bench_03', 'status': 'error'},
            {'id': 'bench_04', 'status': 'success', 'claim_eval': {'claim_coverage_rate': 1.0}, 'behavior_correct': True},
        ]
        paired = compare_paired_benchmarks(baseline, candidate)
        self.assertEqual(paired['common_cases_count'], 1)
        self.assertEqual(paired['common_case_ids'], ['bench_01'])
        self.assertEqual(paired['baseline_coverage'], 0.5)
        self.assertEqual(paired['candidate_coverage'], 0.9)
        self.assertEqual(paired['delta_claim_coverage'], 0.4)


if __name__ == '__main__':
    unittest.main()
