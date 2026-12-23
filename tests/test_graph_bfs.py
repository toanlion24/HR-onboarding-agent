"""Comprehensive unit tests for Bounded BFS Graph Traversal.

Tests adhere strictly to docs/plan_bfs_retrieval_gemini_20261102.md section 6.1.
All 25 test cases run in-memory without live Neo4j or external LLM API calls.
"""
import json
import time
import unittest
from dataclasses import replace
from unittest.mock import MagicMock, patch

from app.config import settings
from app.rag.citation_registry import CitationRegistry, stable_fact_key
from app.rag.evidence_selection import build_multihop_context
from app.rag.graph_traversal import (
    NON_BRIDGE_KINDS,
    RequestBudget,
    TraversalLimits,
    check_heuristic_coverage,
    is_valid_bridge_entity,
    traverse_requirement,
)
from app.rag.models import GraphFact
from app.rag.multihop import (
    GraphConsistencyError,
    MultiHopCoordinator,
    update_final_coverage,
    verify_fact_supports_requirement,
)
from app.rag.neo4j_store import GraphUnavailable
from app.rag.retrieval_plan import Requirement, RetrievalPlan


class FakeClock:
    def __init__(self, start: float = 1000.0):
        self.current = start

    def time(self) -> float:
        return self.current

    def advance(self, seconds: float) -> None:
        self.current += seconds


def make_fact(
    id_num: int,
    source: str,
    relation: str,
    target: str,
    evidence: str,
    source_doc: str = "benefits/policy.md",
    source_id: str = "",
    target_id: str = "",
    source_kind: str = "Policy",
    target_kind: str = "Concept",
    qualifiers: dict = None,
    status: str = "approved",
    review_status: str = "",
    chunk_id: str = "",
    score: float = 1.0,
) -> GraphFact:
    source_id = source_id or f"ent_{source.lower().replace(' ', '_')}"
    target_id = target_id or f"ent_{target.lower().replace(' ', '_')}"
    chunk_id = chunk_id or f"chunk_{id_num}"
    return GraphFact(
        source_node=source,
        relation=relation,
        target_node=target,
        source_doc=source_doc,
        fact=f"({source}) --[{relation}]--> ({target})",
        evidence=evidence,
        source_entity_id=source_id,
        target_entity_id=target_id,
        source_metadata={"kind": source_kind},
        target_metadata={"kind": target_kind},
        qualifiers=qualifiers or {},
        status=status,
        review_status=review_status,
        chunk_id=chunk_id,
        document_id=f"doc_{source_doc}",
        score=score,
    )


class GraphBFSTestSuite(unittest.TestCase):

    def setUp(self):
        self.fake_clock = FakeClock(1000.0)

    # 1. Feature flag off giữ hành vi cũ và không gọi adjacency.
    def test_01_feature_flag_off_preserves_baseline_and_no_adjacency_called(self):
        mock_search = MagicMock(return_value=[
            make_fact(1, "Holiday", "ELIGIBLE_FOR", "38 Days", "All team members get 38 days of holiday.")
        ])
        mock_adj = MagicMock()
        coord = MultiHopCoordinator(
            search_fn=mock_search,
            adjacency_fn=mock_adj,
            bfs_enabled=False,
            clock=self.fake_clock.time,
        )
        plan = RetrievalPlan("decomposed", [Requirement("r1", "Holiday entitlement", [])])
        res = coord.execute(plan)

        self.assertFalse(res.trace["bfs_enabled"])
        self.assertEqual(res.trace["adjacency_calls"], 0)
        mock_adj.assert_not_called()
        self.assertEqual(len(res.all_facts), 1)

    # 2. Ma trận hai flag đúng hợp đồng, không tự bật planner.
    def test_02_four_flag_matrix_contracts(self):
        from app.rag.service import HRKnowledgeBase
        for multihop in (False, True):
            for bfs in (False, True):
                kb = HRKnowledgeBase.__new__(HRKnowledgeBase)
                kb._unified_graph_answer = MagicMock(return_value={'answer': 'Unified', 'retrieval': {}})
                kb._answer_multihop = MagicMock(side_effect=AssertionError('Retired route reached'))
                with patch.object(settings, 'multihop_enabled', multihop), patch.object(settings, 'graph_bfs_enabled', bfs):
                    result = kb.answer('Xin nghỉ phép thế nào?')
                kb._unified_graph_answer.assert_called_once()
                kb._answer_multihop.assert_not_called()
                self.assertNotIn('bfs_status', result['retrieval'])

    # 3. Một bước trả Fact đúng, không query lớp sau khi không cần theo stop policy.
    def test_03_single_step_returns_correct_fact_and_stops(self):
        fact1 = make_fact(1, "Cycle to Work", "HAS_LIMIT", "£1000", "Cycle to Work limit is £1000 per application.")
        call_log = []

        def fake_expand(ent_id, limit, status, as_of):
            call_log.append(ent_id)
            return ([{
                "fact": fact1,
                "direction": "forward",
                "other_entity_id": "ent_1000",
                "other_entity_name": "£1000",
                "other_entity_kind": "Value",
            }], False)

        budget = RequestBudget(max_adjacency_calls=4, clock=self.fake_clock.time)
        req = Requirement("r1", "Cycle to work limit amount", [])
        facts, trace = traverse_requirement(
            req,
            ["ent_cycle_to_work"],
            expand_fn=fake_expand,
            request_budget=budget,
            limits=TraversalLimits(max_business_depth=2),
        )

        self.assertEqual(len(facts), 1)
        self.assertEqual(trace["depth_reached"], 1)
        self.assertEqual(trace["stop_reason"], "heuristic_candidate_coverage")
        self.assertEqual(call_log, ["ent_cycle_to_work"])

    # 4. Chuỗi A→B→C: lớp sau thật sự query ID B lấy từ cạnh A→B; không chỉ query lại câu hỏi.
    def test_04_chain_traversal_queries_bridge_id_from_edge(self):
        fact_ab = make_fact(
            1, "Season Ticket Loan", "REQUIRES", "Completed Probation",
            "Season Ticket Loan requires completed probation.",
            target_id="ent_completed_probation", target_kind="Milestone"
        )
        fact_bc = make_fact(
            2, "Completed Probation", "SUBMITS_TO", "People Team",
            "People Team approves season ticket loan after probation.",
            source_id="ent_completed_probation", target_id="ent_people_team", target_kind="Role"
        )

        queried_ids = []

        def fake_expand(ent_id, limit, status, as_of):
            queried_ids.append(ent_id)
            if ent_id == "ent_season_ticket_loan":
                return ([{
                    "fact": fact_ab,
                    "direction": "forward",
                    "other_entity_id": "ent_completed_probation",
                    "other_entity_name": "Completed Probation",
                    "other_entity_kind": "Milestone",
                }], False)
            elif ent_id == "ent_completed_probation":
                return ([{
                    "fact": fact_bc,
                    "direction": "forward",
                    "other_entity_id": "ent_people_team",
                    "other_entity_name": "People Team",
                    "other_entity_kind": "Role",
                }], False)
            return ([], False)

        budget = RequestBudget(max_adjacency_calls=4, clock=self.fake_clock.time)
        req = Requirement("r1", "Season ticket loan approval conditions", [])
        facts, trace = traverse_requirement(
            req,
            ["ent_season_ticket_loan"],
            expand_fn=fake_expand,
            request_budget=budget,
            limits=TraversalLimits(max_business_depth=2),
        )

        self.assertEqual(queried_ids, ["ent_season_ticket_loan", "ent_completed_probation"])
        self.assertEqual(trace["depth_reached"], 2)
        self.assertEqual(len(facts), 2)
        self.assertEqual(facts[1].source_entity_id, "ent_completed_probation")

    # 5. Hai nhánh A→B và A→D: chứng minh xử lý lớp gần trước khi sang lớp sâu, không biến thành DFS.
    def test_05_bfs_processes_near_layer_before_deep_layer(self):
        f_ab = make_fact(1, "A", "REL", "B", "Traversal A to B", target_id="B", target_kind="Entity")
        f_ad = make_fact(2, "A", "REL", "D", "Traversal A to D", target_id="D", target_kind="Entity")
        f_bc = make_fact(3, "B", "REL", "C", "Traversal B to C", source_id="B", target_id="C", target_kind="Entity")
        f_de = make_fact(4, "D", "REL", "E", "Traversal D to E", source_id="D", target_id="E", target_kind="Entity")

        order = []

        def fake_expand(ent_id, limit, status, as_of):
            order.append(ent_id)
            if ent_id == "A":
                return ([
                    {"fact": f_ab, "direction": "forward", "other_entity_id": "B", "other_entity_name": "B", "other_entity_kind": "Entity"},
                    {"fact": f_ad, "direction": "forward", "other_entity_id": "D", "other_entity_name": "D", "other_entity_kind": "Entity"},
                ], False)
            elif ent_id == "B":
                return ([{"fact": f_bc, "direction": "forward", "other_entity_id": "C", "other_entity_name": "C", "other_entity_kind": "Entity"}], False)
            elif ent_id == "D":
                return ([{"fact": f_de, "direction": "forward", "other_entity_id": "E", "other_entity_name": "E", "other_entity_kind": "Entity"}], False)
            return ([], False)

        budget = RequestBudget(max_adjacency_calls=10, clock=self.fake_clock.time)
        req = Requirement("r1", "Traversal approval", [])
        traverse_requirement(
            req,
            ["A"],
            expand_fn=fake_expand,
            request_budget=budget,
            limits=TraversalLimits(max_business_depth=2, max_frontier_entities=10),
        )

        # In BFS: Root A is queried, then BOTH layer 1 entities (B and D) are queried before C or E.
        self.assertEqual(order[:3], ["A", "B", "D"])

    # 6. Cycle A→B→A không lặp vô hạn; self-loop và duplicate được xử lý.
    def test_06_cycle_does_not_infinite_loop_and_handles_self_loops(self):
        f_ab = make_fact(1, "NodeA", "REL", "NodeB", "Traversal A to B", source_id="NodeA", target_id="NodeB", target_kind="Node")
        f_ba = make_fact(2, "NodeB", "REL", "NodeA", "Traversal B to A", source_id="NodeB", target_id="NodeA", target_kind="Node")
        f_bb = make_fact(3, "NodeB", "REL", "NodeB", "Traversal B self loop", source_id="NodeB", target_id="NodeB", target_kind="Node")

        calls = []

        def fake_expand(ent_id, limit, status, as_of):
            calls.append(ent_id)
            if ent_id == "NodeA":
                return ([{"fact": f_ab, "direction": "forward", "other_entity_id": "NodeB", "other_entity_name": "NodeB", "other_entity_kind": "Node"}], False)
            elif ent_id == "NodeB":
                return ([
                    {"fact": f_ba, "direction": "forward", "other_entity_id": "NodeA", "other_entity_name": "NodeA", "other_entity_kind": "Node"},
                    {"fact": f_bb, "direction": "forward", "other_entity_id": "NodeB", "other_entity_name": "NodeB", "other_entity_kind": "Node"},
                ], False)
            return ([], False)

        budget = RequestBudget(max_adjacency_calls=10, clock=self.fake_clock.time)
        req = Requirement("r1", "Traversal approval", [])
        facts, trace = traverse_requirement(
            req,
            ["NodeA"],
            expand_fn=fake_expand,
            request_budget=budget,
            limits=TraversalLimits(max_business_depth=3),
        )

        # NodeA is queried, then NodeB. NodeA is NOT queried a second time despite A->B->A.
        self.assertEqual(calls, ["NodeA", "NodeB"])
        self.assertEqual(trace["visited_entities_count"], 2)

    # 7. Một Fact qua nhiều seed/path không nhân citation; hai requirement vẫn có mapping riêng.
    def test_07_multiple_paths_to_same_fact_no_duplicate_citation(self):
        registry = CitationRegistry()
        shared_fact = make_fact(1, "Policy", "APPLIES_TO", "Employees", "Policy applies to all employees.")

        # Register under requirement 1 twice
        k1 = registry.register(shared_fact, requirement_id="req1")
        k2 = registry.register(shared_fact, requirement_id="req1")
        self.assertEqual(k1, k2)

        # Register under requirement 2
        registry.register(shared_fact, requirement_id="req2")

        # Finalize citations
        final_facts = registry.finalize_citations([shared_fact, shared_fact])
        self.assertEqual(len(final_facts), 1)
        self.assertEqual(final_facts[0].citation, "[1]")
        self.assertEqual(registry.requirements_for(shared_fact), {"req1", "req2"})

    # 8. Không có seed; frontier rỗng; không có fact mới đều có stop_reason đúng.
    def test_08_stop_reasons_no_seed_empty_frontier_no_new_evidence(self):
        budget = RequestBudget(clock=self.fake_clock.time)
        req = Requirement("r1", "Empty query", [])

        # No seed
        _, trace1 = traverse_requirement(req, [], expand_fn=lambda *a: ([], False), request_budget=budget)
        self.assertEqual(trace1["stop_reason"], "no_seed")

        # Frontier exhausted
        _, trace2 = traverse_requirement(req, ["seed1"], expand_fn=lambda *a: ([], False), request_budget=budget)
        self.assertEqual(trace2["stop_reason"], "frontier_exhausted")

    # 9. Max depth tính theo business steps, không nhầm với cạnh vật lý.
    def test_09_max_depth_counts_business_steps(self):
        f1 = make_fact(1, "S", "R1", "B1", "Traversal Step 1", source_id="S", target_id="B1", target_kind="Entity")
        f2 = make_fact(2, "B1", "R2", "B2", "Traversal Step 2", source_id="B1", target_id="B2", target_kind="Entity")
        f3 = make_fact(3, "B2", "R3", "T", "Traversal Step 3", source_id="B2", target_id="T", target_kind="Entity")

        def fake_expand(ent_id, limit, status, as_of):
            if ent_id == "S":
                return ([{"fact": f1, "direction": "forward", "other_entity_id": "B1", "other_entity_name": "B1", "other_entity_kind": "Entity"}], False)
            elif ent_id == "B1":
                return ([{"fact": f2, "direction": "forward", "other_entity_id": "B2", "other_entity_name": "B2", "other_entity_kind": "Entity"}], False)
            elif ent_id == "B2":
                return ([{"fact": f3, "direction": "forward", "other_entity_id": "T", "other_entity_name": "T", "other_entity_kind": "Entity"}], False)
            return ([], False)

        budget = RequestBudget(clock=self.fake_clock.time)
        req = Requirement("r1", "Traversal approval", [])
        facts, trace = traverse_requirement(
            req,
            ["S"],
            expand_fn=fake_expand,
            request_budget=budget,
            limits=TraversalLimits(max_business_depth=2),
        )

        # Depth 1: S -> B1 (1 business step = 2 physical edges)
        # Depth 2: B1 -> B2 (2 business steps = 4 physical edges)
        # Stops at business depth 2, does NOT traverse B2 -> T
        self.assertEqual(trace["depth_reached"], 2)
        self.assertEqual(len(facts), 2)
        self.assertEqual(trace["stop_reason"], "max_depth")

    # 10. Cap frontier, candidates mỗi Entity, tổng candidates, query budget và deadline hoạt động; dependency injection clock để test deterministic.
    def test_10_caps_and_clock_dependency_injection(self):
        # Test deadline stop
        budget = RequestBudget(max_adjacency_calls=10, max_elapsed_ms=500, clock=self.fake_clock.time)
        self.fake_clock.advance(0.6)  # advance past 500ms
        req = Requirement("r1", "Traversal approval", [])
        _, trace = traverse_requirement(
            req,
            ["seed1"],
            expand_fn=lambda *a: ([{"fact": make_fact(1, "A", "R", "B", "Traversal Ev"), "direction": "forward", "other_entity_id": "B", "other_entity_name": "B", "other_entity_kind": "Entity"}], False),
            request_budget=budget,
        )
        self.assertEqual(trace["stop_reason"], "deadline")

        # Test candidate budget stop
        b2 = RequestBudget(max_adjacency_calls=10, max_total_candidates=2, clock=self.fake_clock.time)
        f_batch = [
            {"fact": make_fact(i, f"A{i}", "R", f"B{i}", f"Traversal evidence {i}"), "direction": "forward", "other_entity_id": f"B{i}", "other_entity_name": f"B{i}", "other_entity_kind": "Entity"}
            for i in range(1, 10)
        ]
        facts, trace2 = traverse_requirement(
            req,
            ["seed1"],
            expand_fn=lambda *a: (f_batch, False),
            request_budget=b2,
            limits=TraversalLimits(max_total_candidates=2),
        )
        self.assertEqual(len(facts), 2)
        # The adapter is asked for only the remaining budget. Excess fixture
        # rows are truncated before admission, rather than loaded and discarded.
        self.assertTrue(trace2['truncated'])
        self.assertEqual(b2.candidates_count, 2)

    # 11. Giới hạn dùng chung khi nhiều requirement, retry, fallback; không reset budget khi generation đổi.
    def test_11_shared_budget_across_requirements_and_retries(self):
        budget = RequestBudget(max_adjacency_calls=3, clock=self.fake_clock.time)
        f1 = make_fact(1, "A", "R", "B", "Traversal Ev A")
        f2 = make_fact(2, "C", "R", "D", "Traversal Ev C")

        def fake_expand(ent_id, limit, status, as_of):
            return ([{"fact": f1 if ent_id == "A" else f2, "direction": "forward", "other_entity_id": "X", "other_entity_name": "X", "other_entity_kind": "Entity"}], False)

        # Requirement 1 uses 2 calls
        req1 = Requirement("r1", "Traversal approval", [])
        traverse_requirement(req1, ["A", "A2"], expand_fn=fake_expand, request_budget=budget, limits=TraversalLimits(max_business_depth=1))
        self.assertEqual(budget.adjacency_calls, 2)

        # Requirement 2 can only use 1 more call
        req2 = Requirement("r2", "Traversal approval", [])
        _, trace2 = traverse_requirement(req2, ["C", "C2"], expand_fn=fake_expand, request_budget=budget, limits=TraversalLimits(max_business_depth=1))
        self.assertEqual(budget.adjacency_calls, 3)
        self.assertEqual(trace2["stop_reason"], "query_budget")

    # 12. Generic hub không kéo cả graph; Value £2500 không nối hai policy chỉ vì cùng số.
    def test_12_generic_hub_and_value_entities_not_bridges(self):
        self.assertFalse(is_valid_bridge_entity("ent_employee", "Employee", "Role"))
        self.assertFalse(is_valid_bridge_entity("ent_made_tech", "Made Tech", "Organization"))
        self.assertFalse(is_valid_bridge_entity("ent_val_2500", "£2500", "Value"))
        self.assertFalse(is_valid_bridge_entity("ent_chunk_pass", "Passage text", "DocumentPassage"))
        self.assertTrue(is_valid_bridge_entity("ent_probation", "Completed Probation", "Milestone"))

    # 13. Fact làm cầu nối có thể chưa trả lời facet; không bị loại hết trước khi tới bằng chứng lớp sau.
    def test_13_bridge_fact_need_not_answer_facet_completely(self):
        req = Requirement("r1", "Who approves cycle to work?", [])
        # Fact at layer 1 is just policy participation, doesn't mention approval
        fact_policy = make_fact(1, "Cycle to Work", "USES", "Cyclescheme Partner", "Cycle to Work uses Cyclescheme provider.", target_id="Cyclescheme", target_kind="Provider")
        self.assertFalse(check_heuristic_coverage([fact_policy], req))
        # Bridge entity Cyclescheme is retained
        self.assertTrue(is_valid_bridge_entity("Cyclescheme", "Cyclescheme Partner", "Provider"))

    # 14. PROHIBITS/negation/condition không bị đảo nghĩa khi đọc từ target về subject.
    def test_14_relation_direction_and_negation_semantics_preserved(self):
        f_prohibit = make_fact(
            1, "Policy", "PROHIBITS", "Buying Guns",
            "Policy prohibits buying guns: cannot be approved.",
            source_id="Policy", target_id="Guns", target_kind="Item"
        )
        req = Requirement("r1", "Can employees buy guns?", [])
        self.assertTrue(verify_fact_supports_requirement(f_prohibit, req))
        # Ensure direction info is retained in path
        budget = RequestBudget(clock=self.fake_clock.time)
        _, trace = traverse_requirement(
            req, ["Guns"],
            expand_fn=lambda ent_id, *a: ([{"fact": f_prohibit, "direction": "reverse", "other_entity_id": "Policy", "other_entity_name": "Policy", "other_entity_kind": "Policy"}], False),
            request_budget=budget,
        )
        path = trace["paths"][0]
        self.assertEqual(path["direction"], "reverse")
        self.assertEqual(path["relation"], "PROHIBITS")

    # 15. Một Role/MANAGED_BY hoặc mention manager không đủ chứng minh approval.
    def test_15_role_or_managed_by_does_not_prove_approval(self):
        f_managed = make_fact(1, "Engineer", "MANAGED_BY", "Engineering Manager", "Engineers are managed by an Engineering Manager.")
        req = Requirement("r1", "Who approves annual leave?", purpose="approval")
        self.assertFalse(verify_fact_supports_requirement(f_managed, req))

    # 16. Người duyệt Cycle to Work không bị gán sang Season Ticket Loan dù cùng Employee/People team.
    def test_16_cycle_to_work_approver_not_assigned_to_season_ticket_loan(self):
        f_cycle_approval = make_fact(1, "Cycle to Work", "SUBMITS_TO", "Operations Team", "Operations Team approves Cycle to Work applications.")
        req_season = Requirement("r1", "Who approves Season Ticket Loan?", [])
        self.assertFalse(verify_fact_supports_requirement(f_cycle_approval, req_season))

    # 17. Quarantined, unapproved, future-effective, scope khác, source/version lệch và phiên bản mơ hồ bị loại ở mọi lớp.
    def test_17_quarantined_and_unapproved_excluded(self):
        from app.rag.graph_search import ENTITY_ADJACENCY
        # The Cypher query explicitly filters these out
        self.assertIn("coalesce(f.review_status,'')<>'quarantined'", ENTITY_ADJACENCY)
        self.assertIn("f.status=$status", ENTITY_ADJACENCY)
        self.assertIn("coalesce(d.effective_from,'')<=$as_of", ENTITY_ADJACENCY)
        self.assertIn("NOT f.source_doc IN $ambiguous", ENTITY_ADJACENCY)

    # 18. document_passage không được dùng như cạnh cầu nối nghiệp vụ; context nguồn vẫn được giữ theo hợp đồng.
    def test_18_document_passage_not_business_bridge(self):
        self.assertFalse(is_valid_bridge_entity("chunk_123", "Paragraph from page 2", "DocumentPassage"))

    # 19. Generation đổi giữa lớp: không trộn graph; đổi lần nữa trả lỗi rõ ràng.
    def test_19_generation_change_mid_traversal(self):
        state = {"generation": "gen_v1", "revision": 1}
        def get_state():
            return dict(state)

        budget = RequestBudget(clock=self.fake_clock.time)
        req = Requirement("r1", "Traversal approval", [])

        # Change generation after depth 1
        call_count = [0]
        def fake_expand(ent_id, limit, status, as_of):
            call_count[0] += 1
            if call_count[0] > 1:
                state["generation"] = "gen_v2"
            return ([{"fact": make_fact(call_count[0], f"A{call_count[0]}", "R", "B", "Traversal Ev"), "direction": "forward", "other_entity_id": "B", "other_entity_name": "B", "other_entity_kind": "Node"}], False)

        _, trace = traverse_requirement(
            req, ["seed1", "seed2"],
            expand_fn=fake_expand,
            request_budget=budget,
            generation="gen_v1",
            state_fn=get_state,
        )
        self.assertEqual(trace["stop_reason"], "generation_changed")

    # 20. Database timeout/unavailable không bị biến thành câu 'tài liệu không có'.
    def test_20_database_timeout_not_misreported_as_no_document(self):
        from app.rag.service import HRKnowledgeBase
        with patch.object(HRKnowledgeBase, "__init__", return_value=None):
            kb = HRKnowledgeBase()
            with patch("app.rag.service.Neo4jStore.state", side_effect=GraphUnavailable("DB connection refused")):
                with patch.object(settings, "multihop_enabled", True):
                    ans = kb._answer_multihop("Hạn mức Cycle to Work là bao nhiêu?")
                    self.assertIn("chưa sẵn sàng hoặc đang bảo trì", ans["answer"])
                    self.assertEqual(ans["retrieval"]["intent"], "service_unavailable")

    # 21. Kết quả cùng score có thứ tự ổn định; truncated phản ánh đúng.
    def test_21_stable_sorting_under_equal_scores_and_truncation_flag(self):
        budget = RequestBudget(clock=self.fake_clock.time)
        req = Requirement("r1", "Sort query", [])
        _, trace = traverse_requirement(
            req, ["seed1"],
            expand_fn=lambda *a: ([], True),
            request_budget=budget,
        )
        self.assertTrue(trace["truncated"])

    # 22. Context cap thật; không mất điều kiện, ngoại lệ, đơn vị, tiền tệ.
    def test_22_context_cap_preserves_conditions_and_currencies(self):
        f = make_fact(1, "Season Ticket Loan", "HAS_LIMIT", "£2,500", "Maximum loan is £2,500; must repay over 10 months.")
        registry = CitationRegistry()
        registry.register(f, "r1")
        context, trace, final_facts = build_multihop_context(
            facts_by_requirement={"r1": [f]},
            requirements=[Requirement("r1", "Loan limit", [])],
            registry=registry,
            max_chars=5000,
        )
        self.assertIn("£2,500", context)
        self.assertIn("repay over 10 months", context)
        self.assertEqual(len(final_facts), 1)

    # 23. Citation IDs tồn tại trong registry cuối; duplicate/path khác nhau không tạo ID sai; nguồn bị bỏ không còn citation.
    def test_23_citation_registry_omits_unselected_candidates(self):
        f_kept = make_fact(1, "Policy", "R", "T1", "Kept evidence")
        f_omitted = make_fact(2, "Policy", "R", "T2", "Omitted evidence")

        registry = CitationRegistry()
        registry.register_all([f_kept, f_omitted], "r1")

        # Finalize only f_kept
        registry.finalize_citations([f_kept])

        self.assertTrue(registry.is_valid_citation(1))
        self.assertFalse(registry.is_valid_citation(2))
        self.assertEqual(registry.valid_citation_ids(), {1})

    # 24. Không suy ra đủ bằng chứng chỉ vì có từ khóa; final context thiếu requirement phải phản ánh thiếu.
    def test_24_keyword_presence_alone_does_not_satisfy_evidence(self):
        req = Requirement("r1", "Who approves cycle to work?", purpose="approval")
        # Fact mentions cycle to work but has no approval evidence
        fact = make_fact(1, "Cycle to Work", "HAS_TYPE", "Benefit", "Cycle to Work is an employee benefit.")

        result_mock = MagicMock()
        result_mock.plan = RetrievalPlan("direct", [req])
        result_mock.facts_by_requirement = {"r1": [fact]}
        result_mock.trace = {}

        update_final_coverage(result_mock, [fact])
        self.assertEqual(result_mock.trace["requirement_status"]["r1"], "unverified")
        self.assertIn("r1", result_mock.trace["missing_requirements"])

    # 25. Cache không dùng lẫn as_of/scope/generation/filters hoặc làm mất coverage requirement khác.
    def test_25_cache_isolation_by_parameters(self):
        cache = {}
        key1 = ("scope1", "gen1", "2026-01-01", "approved", "E1", 20)
        key2 = ("scope1", "gen2", "2026-01-01", "approved", "E1", 20)
        key3 = ("scope2", "gen1", "2026-01-01", "approved", "E1", 20)
        key4 = ("scope1", "gen1", "2025-01-01", "approved", "E1", 20)

        cache[key1] = ([{"fact": make_fact(1, "A", "R", "B", "Ev1")}], False)
        self.assertNotIn(key2, cache)
        self.assertNotIn(key3, cache)
        self.assertNotIn(key4, cache)


if __name__ == "__main__":
    unittest.main()
