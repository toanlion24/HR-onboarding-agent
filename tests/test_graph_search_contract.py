"""Search regressions expressed with the deployed Entity-Fact-Entity schema."""
import unittest
from dataclasses import replace
from unittest.mock import Mock, patch
from pathlib import Path

from app.rag.models import GraphFact
from app.rag.retrieval_plan import Requirement, RetrievalPlan
from app.rag.graph_traversal import RequestBudget, TraversalLimits, traverse_requirement
from app.rag.policy_support import candidate_coverage, fact_matches_policy, facet_supported
from app.rag.multihop import MultiHopCoordinator
from app.rag.evidence_selection import build_multihop_context
from app.rag.neo4j_store import Neo4jStore
from app.rag.graph_search import GraphSearch


def fact(s, rel, t, text, source='benefits/season_ticket_loan.md'):
    return GraphFact(s, rel, t, source, text, evidence=text, chunk_context=text,
                     source_entity_id=s, target_entity_id=t, chunk_id=s+t,
                     document_id=source, country='GB')


def edge(f, kind='Rule'):
    return {'fact': f, 'direction': 'forward', 'other_entity_id': f.target_entity_id,
            'other_entity_name': f.target_node, 'other_entity_kind': kind}


class SchemaSearchContract(unittest.TestCase):
    def setUp(self):
        self.req = Requirement('approval', 'Who approves Season Ticket Loan?')
        self.loan = fact('Season Ticket Loan', 'REQUIRES', 'Completed probation',
                         'Season Ticket Loan requires completed probation.')
        self.other = fact('Cycle to Work', 'SUBMITS_TO', 'People team',
                          'People team approves Cycle to Work applications.', 'benefits/cycle_to_work_scheme.md')

    def test_wrong_policy_facet_cannot_enter_context_or_stop_search(self):
        self.assertFalse(fact_matches_policy(self.other, self.req))
        self.assertFalse(candidate_coverage([self.loan, self.other], self.req))
        search = lambda *a, **kw: [self.loan, self.other]
        res = MultiHopCoordinator(search_fn=search, bfs_enabled=True,
            adjacency_fn=lambda *a: ([], False), seed_fn=lambda *a, **kw: ['Season Ticket Loan'],
            max_expansion_rounds=0).execute(RetrievalPlan('decomposed', [self.req]))
        context, _, selected = build_multihop_context(res.facts_by_requirement, [self.req], res.registry)
        self.assertNotIn('Cycle to Work', context)
        # Same-policy context stays available to generation, while the missing
        # approval facet remains explicitly missing and is not a fallback answer.
        self.assertEqual(selected, [replace(self.loan, citation='[1]')])
        from app.rag.policy_support import answer_candidate
        self.assertFalse(any(answer_candidate(f, self.req) for f in selected))
        self.assertIn('approval', res.trace['missing_requirements'])

    def test_short_irrelevant_evidence_has_no_production_exception(self):
        f = fact('Coffee', 'PROVIDES', 'Drink', 'Free coffee.', 'office/kitchen.md')
        self.assertFalse(fact_matches_policy(f, self.req))

    def test_approval_for_prerequisite_is_not_approval_for_loan(self):
        f = fact('Probation', 'MANAGED_BY', 'Manager', 'The manager approves probation completion.')
        self.assertFalse(facet_supported(f, self.req, 'approval'))

    def test_same_chunk_other_policy_approval_cannot_supply_facet(self):
        f = replace(self.loan, evidence=self.loan.evidence + ' People team approves Cycle to Work applications.')
        self.assertFalse(candidate_coverage([f], self.req))

    def test_role_mention_is_not_approval(self):
        f = replace(self.loan, evidence='Season Ticket Loan applicants should ask their manager about probation.')
        self.assertFalse(candidate_coverage([f], self.req))

    def test_vietnamese_query_uses_same_policy_anchor(self):
        req = Requirement('r', 'Ai phê duyệt season ticket loan?')
        f = replace(self.loan, evidence='People team approves Season Ticket Loan applications.')
        self.assertTrue(candidate_coverage([f], req))
        self.assertFalse(candidate_coverage([self.other], req))

    def test_traversal_follows_real_bridge_ids_and_keeps_proof_chain(self):
        req = Requirement('r', 'Season Ticket Loan conditions and duration')
        first = self.loan
        second = fact('Completed probation', 'HAS_DURATION', 'Three months',
                      'Season Ticket Loan requires completed probation after three months.')
        calls = []
        def expand(eid, *a, **kw):
            calls.append(eid)
            return ([edge(first)], False) if eid == first.source_entity_id else ([edge(second, 'Value')], False)
        fs, trace = traverse_requirement(req, ['Season Ticket Loan'], expand_fn=expand,
            request_budget=RequestBudget(), limits=TraversalLimits(max_business_depth=2))
        self.assertEqual(calls, ['Season Ticket Loan', 'Completed probation'])
        self.assertEqual(len(fs), 2)
        self.assertEqual(len(trace['paths'][-1]['chain']), 2)
        self.assertEqual(trace['paths'][-1]['chain'][0]['to_entity'], second.source_entity_id)

    def test_passage_and_rejected_fact_never_create_frontier(self):
        for f in (replace(self.loan, evidence_kind='document_passage'), self.other):
            with self.subTest(f=f.evidence_kind):
                expand = Mock(return_value=([edge(f, 'Information')], False))
                traverse_requirement(self.req, ['Season Ticket Loan'], expand_fn=expand,
                                     request_budget=RequestBudget())
                self.assertEqual(expand.call_count, 1)

    def test_deadline_is_minimum_and_reaches_database_adapter(self):
        clock = lambda: 1000.0
        budget = RequestBudget(deadline=1030, max_elapsed_ms=1500, clock=clock)
        self.assertEqual(budget.deadline, 1001.5)
        seen = []
        def expand(*args, timeout=None):
            seen.append(timeout)
            return [], False
        traverse_requirement(self.req, ['Season Ticket Loan'], expand_fn=expand, request_budget=budget)
        self.assertEqual(seen, [1.5])

    def test_retry_budget_reuse_does_not_reset_deadline(self):
        budget = RequestBudget(deadline=1030, max_elapsed_ms=1500, clock=lambda: 1000.0)
        coord = MultiHopCoordinator(search_fn=lambda *a, **kw: [], bfs_enabled=True,
            adjacency_fn=lambda *a: ([], False), budget=budget, clock=lambda: 1001.0)
        self.assertIs(coord.budget, budget)
        self.assertEqual(coord.budget.remaining_time_ms(), 1500)

    def test_adjacency_passes_timeout_into_read_transaction(self):
        with patch.object(Neo4jStore, 'read', return_value=([], False)) as read:
            GraphSearch.get_entity_adjacency('seed', timeout=.4)
        self.assertGreater(read.call_args.kwargs['timeout'], 0)
        self.assertLessEqual(read.call_args.kwargs['timeout'], .4)

    def test_live_client_transaction_timeout_maps_to_service_unavailable(self):
        from neo4j.exceptions import ClientError
        from app.rag.neo4j_store import GraphUnavailable
        error = ClientError('transaction exceeded deadline')
        error._neo4j_code = 'Neo.ClientError.Transaction.TransactionTimedOutClientConfiguration'
        with patch.object(Neo4jStore, 'driver', side_effect=error):
            with self.assertRaises(GraphUnavailable):
                Neo4jStore.read(lambda tx: [], timeout=.1)

    def test_rejected_candidates_still_consume_candidate_budget(self):
        budget = RequestBudget(max_total_candidates=1)
        expand = Mock(return_value=([edge(self.other)], False))
        traverse_requirement(self.req, ['one', 'two'], expand_fn=expand, request_budget=budget)
        self.assertEqual(budget.candidates_count, 1)
        self.assertEqual(expand.call_count, 1)

    def test_satisfied_facet_skips_adjacency(self):
        f = replace(self.loan, evidence='People team approves Season Ticket Loan applications.')
        expand = Mock()
        _, trace = traverse_requirement(self.req, ['seed'], initial_facts=[f], expand_fn=expand,
                                       request_budget=RequestBudget())
        expand.assert_not_called()
        self.assertEqual(trace['depth_reached'], 0)

    def test_duration_number_is_not_a_monetary_limit(self):
        req = Requirement('r', 'Season Ticket Loan maximum amount')
        f = replace(self.loan, evidence='Season Ticket Loan repayments last 12 months.')
        self.assertFalse(candidate_coverage([f], req))

    def test_two_technology_policies_are_not_interchangeable(self):
        req = Requirement('r', 'Work Ready budget')
        f = fact('TechScheme', 'HAS_LIMIT', 'Amount', 'TechScheme has a GBP 1000 limit.',
                 'benefits/help_to_buy_tech.md')
        self.assertFalse(fact_matches_policy(f, req))

    def test_filename_anchor_keeps_application_approver_without_repeated_title(self):
        req = Requirement('r', 'Who approves TechScheme requests?')
        f = fact('application', 'SUBMITS_TO', 'people team',
            'Once you have completed the application it will be sent to a member of the people team to approve your request.',
            'benefits/help_to_buy_tech.md')
        self.assertTrue(fact_matches_policy(f, req))
        self.assertTrue(facet_supported(f, req, 'approval'))

    def test_uncertainty_is_not_replaced_by_an_unrelated_excerpt(self):
        from app.rag.answer_checks import answer_issues
        text = 'Mình chưa thấy thông tin về việc chuyển phép trong tài liệu hiện có. Bạn vui lòng liên hệ HR để xác nhận.'
        self.assertEqual(answer_issues(text, [self.loan]), [])
        self.assertIn('missing_citation', answer_issues(text + ' Nhân viên được nghỉ phép.', [self.loan]))
        self.assertTrue(answer_issues(text + ' Bạn được nghỉ 30 ngày.', [self.loan]))

    def test_fallback_reserves_approver_and_schedule_before_filling(self):
        from app.rag.policy_support import fallback_candidates
        approval = fact('application', 'SUBMITS_TO', 'people team',
            'The application is sent to the people team to approve your request.', 'benefits/help_to_buy_tech.md')
        schedule = fact('applications', 'HAS_CONDITION', 'Friday',
            'We will review all new applications every Friday afternoon.', 'benefits/help_to_buy_tech.md')
        junk = replace(self.loan, source_doc='benefits/help_to_buy_tech.md',
                       source_node='TechScheme', evidence='TechScheme has a GBP 2000 limit.', score=100)
        reqs = [Requirement('who', 'Who approves TechScheme?'), Requirement('when', 'When are TechScheme applications reviewed?')]
        selected = fallback_candidates([junk, approval, schedule], reqs)
        self.assertEqual(selected[:2], [approval, schedule])

    def test_two_policy_amounts_cannot_be_covered_by_one_policy(self):
        req = Requirement('r', 'Work Ready and Season Ticket Loan maximum amounts')
        loan = replace(self.loan, evidence="Season Ticket Loan offers up to one month's net salary.")
        self.assertFalse(candidate_coverage([loan], req))

    def test_actual_cache_hit_does_not_consume_another_query(self):
        req = Requirement('r', 'Season Ticket Loan conditions')
        cache, budget = {}, RequestBudget(max_adjacency_calls=1)
        expand = Mock(return_value=([edge(self.loan)], False))
        for _ in range(2):
            fs, _ = traverse_requirement(req, ['loan'], expand_fn=expand,
                                        cache=cache, request_budget=budget)
            self.assertEqual(fs, [self.loan])
        self.assertEqual(expand.call_count, 1)
        self.assertEqual(budget.cache_hits, 1)

    def test_actual_cache_scope_isolation(self):
        cache, budget = {}, RequestBudget(max_adjacency_calls=4)
        req = Requirement('r', 'Season Ticket Loan conditions')
        expand = Mock(return_value=([edge(self.loan)], False))
        for scope in ('one', 'two'):
            traverse_requirement(req, ['loan'], expand_fn=expand, cache=cache,
                                 request_budget=budget, scope=scope)
        self.assertEqual(expand.call_count, 2)

    def test_split_facets_coverage_matches_final_context(self):
        req = Requirement('r', 'Season Ticket Loan conditions and duration')
        duration = fact('Season Ticket Loan', 'HAS_DURATION', 'Period',
                        'Season Ticket Loan repayments last 12 months.')
        coord = MultiHopCoordinator(search_fn=lambda *a, **kw: [self.loan, duration],
            bfs_enabled=True, seed_fn=lambda *a, **kw: ['loan'], adjacency_fn=Mock(), max_expansion_rounds=0)
        result = coord.execute(RetrievalPlan('decomposed', [req]))
        self.assertEqual(result.trace['requirement_status']['r'], 'found')
        _, _, selected = build_multihop_context(result.facts_by_requirement, [req], result.registry)
        from app.rag.multihop import update_final_coverage
        update_final_coverage(result, selected)
        self.assertEqual(result.trace['requirement_status']['r'], 'found')
        update_final_coverage(result, [self.loan])
        self.assertEqual(result.trace['requirement_status']['r'], 'unverified')


class SnapshotProvenanceContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path('data/backups/neo4j_pre_production_20261026_040644.json')
        if not path.exists():
            raise unittest.SkipTest('Optional snapshot file unavailable')
        from scratch.snapshot_graph_search import SnapshotGraphSearch
        cls.snapshot = SnapshotGraphSearch(path)

    def test_document_status_and_version_filters_match_read_contract(self):
        snap = self.snapshot
        for eid in snap.entities:
            rows, _ = snap.get_entity_adjacency(eid, as_of='2026-11-02')
            if rows:
                break
        self.assertTrue(rows)
        target = rows[0]['fact']
        doc = snap.documents[target.document_id]
        original = dict(doc)
        try:
            for changes in ({'status': 'draft'}, {'version': 'mismatch'}, {'effective_from': '2099-01-01'}):
                doc.update(original)
                doc.update(changes)
                actual, _ = snap.get_entity_adjacency(eid, as_of='2026-11-02')
                self.assertFalse(any(f['fact'].document_id == target.document_id for f in actual))
        finally:
            doc.clear()
            doc.update(original)
        self.assertTrue(snap.verify_unchanged())

    def test_actual_approver_survives_ranking_cutoff(self):
        selected = self.snapshot.search('Who approves TechScheme applications?', limit=8, as_of='2026-11-03')
        self.assertTrue(any('people team to approve your request' in f.evidence for f in selected))
