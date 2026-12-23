"""Test suite for Stage 3: BFS Budget and Fairness Constraints.

Validates:
1. Dense hub entity does not starve sibling seeds of expansion opportunities.
2. Fair round-robin seed allocation across requirements.
3. Distinction between fully explored vs partially explored entities.
4. Stable ordering and offset tracking for resumed exploration.
5. Cycle and loop prevention in graph traversal.
6. Distinction between database rows read vs unique facts admitted.
7. Candidate budget exhaustion mid-turn halts cleanly.
"""
import unittest
from unittest.mock import MagicMock, patch

import numpy as np

from app.rag.graph_retrieval import (
    BATCH_ENTITY_ADJACENCY,
    GraphRetrievalCoordinator,
    RetrievalConfig,
    GraphConsistencyError,
)
from app.rag.citation_registry import stable_fact_key
from app.rag.models import GraphFact
from app.rag.neo4j_store import Neo4jStore
from app.rag.retrieval_plan import Requirement
from app.rag.semantic_index import IndexRecord
from app.rag.semantic_linking import (
    HYDRATE_FACTS,
    VALIDATE_ENTITIES,
    SemanticCandidate,
)


class MockEncoder:
    def __init__(self, dim=32):
        self.dimension = dim
        self.model_name = "mock-model"
        self.model_revision = "rev-1"
        self.query_prefix = "query: "
        self.passage_prefix = "passage: "

    def encode_queries(self, queries):
        return np.ones((len(queries), self.dimension), dtype=np.float32) / np.sqrt(self.dimension)

    def encode_passages(self, passages):
        return np.ones((len(passages), self.dimension), dtype=np.float32) / np.sqrt(self.dimension)


class Stage3BFSBudgetFairnessTests(unittest.TestCase):
    def setUp(self):
        self.backend = MockEncoder()
        self.scope = "hr-test-stage3"

    def _make_mock_index(self, fact_ids):
        index = MagicMock()
        index.fact_vectors = np.ones((len(fact_ids), 32), dtype=np.float32) / np.sqrt(32)
        index.fact_records = [
            IndexRecord(i, "fact", fid, self.scope, "gen-1", f"h_{fid}", f"text {fid}")
            for i, fid in enumerate(fact_ids)
        ]
        index.fact_rows_by_identity = {fid: [i] for i, fid in enumerate(fact_ids)}
        return index

    def test_01_dense_hub_does_not_starve_sibling_seed(self):
        """A hub entity with 50 facts must not starve a sibling entity with 2 facts."""
        config = RetrievalConfig(
            max_business_depth=1,
            max_candidates_per_entity=5,
            max_total_candidates=20,
            semantic_score_threshold=-1.0,
        )
        coord = GraphRetrievalCoordinator(scope=self.scope, backend=self.backend, config=config)

        cand_hub = SemanticCandidate("entity", "ent_hub", 0.95, self.scope, "gen-1", "h1")
        cand_niche = SemanticCandidate("entity", "ent_niche", 0.90, self.scope, "gen-1", "h2")

        # 50 facts for hub
        hub_rows = [
            {
                "row": {"id": 1000 + i, "fact_id": f"hub_{i}", "source_node": "Hub Policy", "relation": "HAS_RULE",
                        "target_node": f"Rule {i}", "evidence": f"Rule {i} details", "status": "approved",
                        "source_doc": "hub.md", "chunk_id": f"c_{i}", "version": "1.0",
                        "source_entity_id": "ent_hub", "target_entity_id": f"rule_{i}"},
                "s_id": "ent_hub", "s_name": "Hub Policy", "s_kind": "Policy", "s_metadata": "{}",
                "t_id": f"rule_{i}", "t_name": f"Rule {i}", "t_kind": "Rule", "t_metadata": "{}",
                "chunk_context": "Context", "direction": "forward", "seed_entity_id": "ent_hub",
                "total_entity_facts": 50,
            }
            for i in range(50)
        ]
        # 2 facts for niche
        niche_rows = [
            {
                "row": {"id": 2000 + i, "fact_id": f"niche_{i}", "source_node": "Niche Policy", "relation": "HAS_RULE",
                        "target_node": f"Special {i}", "evidence": f"Special {i} details", "status": "approved",
                        "source_doc": "niche.md", "chunk_id": f"cn_{i}", "version": "1.0",
                        "source_entity_id": "ent_niche", "target_entity_id": f"special_{i}"},
                "s_id": "ent_niche", "s_name": "Niche Policy", "s_kind": "Policy", "s_metadata": "{}",
                "t_id": f"special_{i}", "t_name": f"Special {i}", "t_kind": "Rule", "t_metadata": "{}",
                "chunk_context": "Context", "direction": "forward", "seed_entity_id": "ent_niche",
                "total_entity_facts": 2,
            }
            for i in range(2)
        ]

        index = self._make_mock_index([f"hub_{i}" for i in range(50)] + ["niche_0", "niche_1"])

        tx = MagicMock()
        def mock_query(cypher, **kwargs):
            res = MagicMock()
            if cypher == VALIDATE_ENTITIES:
                res.data.return_value = [
                    {"entity_id": "ent_hub", "name": "Hub Policy", "kind": "Policy"},
                    {"entity_id": "ent_niche", "name": "Niche Policy", "kind": "Policy"},
                ]
            elif cypher == BATCH_ENTITY_ADJACENCY:
                # Mock returns combined rows
                res.data.return_value = hub_rows + niche_rows
            else:
                res.data.return_value = []
            return res

        tx.run.side_effect = mock_query

        with patch.object(Neo4jStore, "state", return_value={"ready": True, "generation": "gen-1", "revision": 1}), \
             patch.object(Neo4jStore, "read", side_effect=lambda fn, **kw: fn(tx)), \
             patch("app.rag.graph_retrieval.IndexRegistry.load_current", return_value=index), \
             patch("app.rag.graph_retrieval.get_semantic_candidates", return_value=([cand_hub, cand_niche], {})), \
             patch("app.rag.graph_retrieval.get_ambiguous_document_sources", return_value=[]):
            res = coord.retrieve("company policies")

        hub_facts = [f for f in res.facts if "hub_" in f.fact_id]
        niche_facts = [f for f in res.facts if "niche_" in f.fact_id]

        # Hub must be capped by per_entity_limit (5), not consuming all slots
        self.assertLessEqual(len(hub_facts), 5)
        # Niche must NOT be starved: all its 2 facts must be retrieved!
        self.assertEqual(len(niche_facts), 2)
        # Check tracking
        self.assertIn("ent_hub", res.trace["partially_explored_entities"])
        self.assertIn("ent_niche", res.trace["fully_explored_entities"])

    def test_02_fair_seed_allocation_across_requirements(self):
        """When multiple requirements have candidates, seeds are allocated fairly via round-robin."""
        config = RetrievalConfig(max_seed_entities=4)
        coord = GraphRetrievalCoordinator(scope=self.scope, backend=self.backend, config=config)

        # Requirement 1 has 5 seeds; Requirement 2 has 2 seeds
        req1 = Requirement("req_1", "pension details")
        req2 = Requirement("req_2", "cycle to work limit")

        cands_req1 = [SemanticCandidate("entity", f"pension_seed_{i}", 0.9, self.scope, "gen-1", f"h_p{i}") for i in range(5)]
        cands_req2 = [SemanticCandidate("entity", f"cycle_seed_{i}", 0.9, self.scope, "gen-1", f"h_c{i}") for i in range(2)]

        index = self._make_mock_index([])

        tx = MagicMock()
        def mock_query(cypher, **kwargs):
            res = MagicMock()
            if cypher == VALIDATE_ENTITIES:
                eids = kwargs.get("entity_ids", [])
                res.data.return_value = [{"entity_id": eid, "name": eid, "kind": "Policy"} for eid in eids]
            else:
                res.data.return_value = []
            return res

        tx.run.side_effect = mock_query

        def fake_get_candidates(query, *args, **kwargs):
            if "pension" in query:
                return cands_req1, {}
            return cands_req2, {}

        with patch.object(Neo4jStore, "state", return_value={"ready": True, "generation": "gen-1", "revision": 1}), \
             patch.object(Neo4jStore, "read", side_effect=lambda fn, **kw: fn(tx)), \
             patch("app.rag.graph_retrieval.IndexRegistry.load_current", return_value=index), \
             patch("app.rag.graph_retrieval.get_semantic_candidates", side_effect=fake_get_candidates), \
             patch("app.rag.graph_retrieval.get_ambiguous_document_sources", return_value=[]):
            res = coord.retrieve([req1, req2])

        seeds = res.trace["seeds"]
        self.assertEqual(len(seeds), 4)
        # Fair round-robin: req1 gets pension_seed_0, req2 gets cycle_seed_0, req1 gets pension_seed_1, req2 gets cycle_seed_1
        pension_seeds = [s for s in seeds if "pension_seed" in s]
        cycle_seeds = [s for s in seeds if "cycle_seed" in s]
        self.assertEqual(len(pension_seeds), 2)
        self.assertEqual(len(cycle_seeds), 2)

    def test_03_cycle_prevention_does_not_loop(self):
        """Graph contains A -> B -> A cycle; BFS must not enter infinite loop or re-expand A."""
        coord = GraphRetrievalCoordinator(
            scope=self.scope,
            backend=self.backend,
            config=RetrievalConfig(max_business_depth=2, strategy="embedding_bfs", semantic_score_threshold=-1.0),
        )
        cand_A = SemanticCandidate("entity", "ent_A", 0.95, self.scope, "gen-1", "h1")
        index = self._make_mock_index(["f_AB", "f_BA"])

        # A -> B
        fact_AB = {
            "row": {"id": 1, "fact_id": "f_AB", "source_node": "Node A", "relation": "RELATES",
                    "target_node": "Node B", "evidence": "A relates to B", "status": "approved",
                    "source_doc": "doc.md", "chunk_id": "c1", "version": "1.0",
                    "source_entity_id": "ent_A", "target_entity_id": "ent_B"},
            "s_id": "ent_A", "s_name": "Node A", "s_kind": "Policy", "s_metadata": "{}",
            "t_id": "ent_B", "t_name": "Node B", "t_kind": "Concept", "t_metadata": "{}",
            "chunk_context": "Context", "direction": "forward", "seed_entity_id": "ent_A",
        }
        # B -> A (cyclic edge!)
        fact_BA = {
            "row": {"id": 2, "fact_id": "f_BA", "source_node": "Node B", "relation": "RELATES",
                    "target_node": "Node A", "evidence": "B relates back to A", "status": "approved",
                    "source_doc": "doc.md", "chunk_id": "c2", "version": "1.0",
                    "source_entity_id": "ent_B", "target_entity_id": "ent_A"},
            "s_id": "ent_B", "s_name": "Node B", "s_kind": "Concept", "s_metadata": "{}",
            "t_id": "ent_A", "t_name": "Node A", "t_kind": "Policy", "t_metadata": "{}",
            "chunk_context": "Context", "direction": "forward", "seed_entity_id": "ent_B",
        }

        call_log = []
        tx = MagicMock()
        def mock_query(cypher, **kwargs):
            res = MagicMock()
            if cypher == VALIDATE_ENTITIES:
                res.data.return_value = [{"entity_id": "ent_A", "name": "Node A", "kind": "Policy"}]
            elif cypher == BATCH_ENTITY_ADJACENCY:
                eids = kwargs.get("entity_ids", [])
                call_log.append(list(eids))
                if "ent_A" in eids:
                    res.data.return_value = [fact_AB]
                elif "ent_B" in eids:
                    res.data.return_value = [fact_BA]
                else:
                    res.data.return_value = []
            else:
                res.data.return_value = []
            return res

        tx.run.side_effect = mock_query

        with patch.object(Neo4jStore, "state", return_value={"ready": True, "generation": "gen-1", "revision": 1}), \
             patch.object(Neo4jStore, "read", side_effect=lambda fn, **kw: fn(tx)), \
             patch("app.rag.graph_retrieval.IndexRegistry.load_current", return_value=index), \
             patch("app.rag.graph_retrieval.get_semantic_candidates", return_value=([cand_A], {})), \
             patch("app.rag.graph_retrieval.get_ambiguous_document_sources", return_value=[]):
            res = coord.retrieve("cycle query")

        # Call log must be [['ent_A'], ['ent_B']] and NEVER call ent_A again
        self.assertEqual(call_log, [["ent_A"], ["ent_B"]])
        # Bridge expansion of B -> A was blocked because A was already in visited_entities / all_seeds
        self.assertEqual(res.trace["depth_reached"], 2)

    def test_04_db_rows_read_vs_unique_facts_distinction(self):
        """Trace accurately distinguishes db_rows_read, duplicate_facts_count, and unique_facts_admitted."""
        coord = GraphRetrievalCoordinator(
            scope=self.scope,
            backend=self.backend,
            config=RetrievalConfig(max_business_depth=2, strategy="embedding_bfs", semantic_score_threshold=-1.0),
        )
        cand_fact = SemanticCandidate("fact", "501", 0.95, self.scope, "gen-1", "h1")
        cand_ent = SemanticCandidate("entity", "ent_X", 0.90, self.scope, "gen-1", "h2")
        index = self._make_mock_index(["501"])

        # Fact 501
        fact_501 = {
            "row": {"id": 501, "fact_id": "501", "source_node": "Node X", "relation": "CONNECTS",
                    "target_node": "Node Y", "evidence": "X connects to Y", "status": "approved",
                    "source_doc": "doc.md", "chunk_id": "c1", "version": "1.0",
                    "source_entity_id": "ent_X", "target_entity_id": "ent_Y"},
            "s_id": "ent_X", "s_name": "Node X", "s_kind": "Policy", "source_metadata": "{}",
            "t_id": "ent_Y", "t_name": "Node Y", "t_kind": "Concept", "target_metadata": "{}",
            "chunk_context": "Context",
        }
        # BFS also returns Fact 501 (duplicate row!)
        fact_501_bfs = dict(fact_501)
        fact_501_bfs["seed_entity_id"] = "ent_X"
        fact_501_bfs["direction"] = "forward"

        tx = MagicMock()
        def mock_query(cypher, **kwargs):
            res = MagicMock()
            if cypher == HYDRATE_FACTS:
                res.data.return_value = [fact_501]
            elif cypher == VALIDATE_ENTITIES:
                res.data.return_value = [{"entity_id": "ent_X", "name": "Node X", "kind": "Policy"}]
            elif cypher == BATCH_ENTITY_ADJACENCY:
                res.data.return_value = [fact_501_bfs]
            else:
                res.data.return_value = []
            return res

        tx.run.side_effect = mock_query

        with patch.object(Neo4jStore, "state", return_value={"ready": True, "generation": "gen-1", "revision": 1}), \
             patch.object(Neo4jStore, "read", side_effect=lambda fn, **kw: fn(tx)), \
             patch("app.rag.graph_retrieval.IndexRegistry.load_current", return_value=index), \
             patch("app.rag.graph_retrieval.get_semantic_candidates", return_value=([cand_fact, cand_ent], {})), \
             patch("app.rag.graph_retrieval.get_ambiguous_document_sources", return_value=[]):
            res = coord.retrieve("duplicate check")

        # 2 total rows read (1 from hydration, 1 from BFS)
        self.assertEqual(res.trace["db_rows_read"], 2)
        # 1 unique fact admitted
        self.assertEqual(res.trace["unique_facts_admitted"], 1)
        # 1 duplicate fact detected
        self.assertEqual(res.trace["duplicate_facts_count"], 1)

    def test_05_candidate_budget_exhaustion_mid_turn(self):
        """When candidate budget is exhausted, traversal stops safely with stop_reason='candidate_budget'."""
        config = RetrievalConfig(
            max_business_depth=2,
            max_candidates_per_entity=10,
            max_total_candidates=3,  # tight budget: only 3 total candidates allowed
            semantic_score_threshold=-1.0,
        )
        coord = GraphRetrievalCoordinator(scope=self.scope, backend=self.backend, config=config)
        cand_ent = SemanticCandidate("entity", "ent_root", 0.95, self.scope, "gen-1", "h1")
        index = self._make_mock_index(["f0", "f1", "f2", "f3", "f4"])

        rows = [
            {
                "row": {"id": 10 + i, "fact_id": f"f{i}", "source_node": "Root", "relation": "HAS",
                        "target_node": f"Child {i}", "evidence": f"Detail {i}", "status": "approved",
                        "source_doc": "doc.md", "chunk_id": f"c_{i}", "version": "1.0",
                        "source_entity_id": "ent_root", "target_entity_id": f"child_{i}"},
                "s_id": "ent_root", "s_name": "Root", "s_kind": "Policy", "s_metadata": "{}",
                "t_id": f"child_{i}", "t_name": f"Child {i}", "t_kind": "Rule", "t_metadata": "{}",
                "chunk_context": "Context", "direction": "forward", "seed_entity_id": "ent_root",
            }
            for i in range(5)
        ]

        tx = MagicMock()
        def mock_query(cypher, **kwargs):
            res = MagicMock()
            if cypher == VALIDATE_ENTITIES:
                res.data.return_value = [{"entity_id": "ent_root", "name": "Root", "kind": "Policy"}]
            elif cypher == BATCH_ENTITY_ADJACENCY:
                res.data.return_value = rows
            else:
                res.data.return_value = []
            return res

        tx.run.side_effect = mock_query

        with patch.object(Neo4jStore, "state", return_value={"ready": True, "generation": "gen-1", "revision": 1}), \
             patch.object(Neo4jStore, "read", side_effect=lambda fn, **kw: fn(tx)), \
             patch("app.rag.graph_retrieval.IndexRegistry.load_current", return_value=index), \
             patch("app.rag.graph_retrieval.get_semantic_candidates", return_value=([cand_ent], {})), \
             patch("app.rag.graph_retrieval.get_ambiguous_document_sources", return_value=[]):
            res = coord.retrieve("budget test")

        self.assertEqual(res.trace["stop_reason"], "candidate_budget")
        self.assertLessEqual(len(res.facts), 3)

    def test_06_pagination_resumes_entity_at_same_depth_and_finds_page2_evidence(self):
        """Entity with facts across multiple pages stays at same business depth; page 2 evidence is retrieved."""
        config = RetrievalConfig(
            max_business_depth=1,
            max_candidates_per_entity=5,
            max_total_candidates=20,
            max_adjacency_calls=4,
            semantic_score_threshold=-1.0,
        )
        coord = GraphRetrievalCoordinator(scope=self.scope, backend=self.backend, config=config)
        cand_ent = SemanticCandidate("entity", "ent_paged", 0.95, self.scope, "gen-1", "h1")

        all_facts = []
        for i in range(12):
            fid = "fact_page2_target" if i == 6 else f"f_paged_{i}"
            all_facts.append({
                "row": {"id": 500 + i, "fact_id": fid, "source_node": "Paged Policy", "relation": "HAS",
                        "target_node": f"Target {i}", "evidence": f"Evidence {i} page data", "status": "approved",
                        "source_doc": "paged.md", "chunk_id": f"cp_{i}", "version": "1.0",
                        "source_entity_id": "ent_paged", "target_entity_id": f"tgt_{i}"},
                "s_id": "ent_paged", "s_name": "Paged Policy", "s_kind": "Policy", "s_metadata": "{}",
                "t_id": f"tgt_{i}", "t_name": f"Target {i}", "t_kind": "Rule", "t_metadata": "{}",
                "chunk_context": "Context", "direction": "forward", "seed_entity_id": "ent_paged",
                "total_entity_facts": 12,
            })

        index = self._make_mock_index([f["row"]["fact_id"] for f in all_facts])

        tx = MagicMock()
        def mock_query(cypher, **kwargs):
            res = MagicMock()
            if cypher == VALIDATE_ENTITIES:
                res.data.return_value = [{"entity_id": "ent_paged", "name": "Paged Policy", "kind": "Policy"}]
            elif cypher == BATCH_ENTITY_ADJACENCY:
                offsets = kwargs.get("entity_offsets", {})
                offset = offsets.get("ent_paged", 0)
                limit = kwargs.get("limit_per_entity", 5)
                page = all_facts[offset:offset+limit]
                res.data.return_value = page
            else:
                res.data.return_value = []
            return res

        tx.run.side_effect = mock_query

        with patch.object(Neo4jStore, "state", return_value={"ready": True, "generation": "gen-1", "revision": 1}), \
             patch.object(Neo4jStore, "read", side_effect=lambda fn, **kw: fn(tx)), \
             patch("app.rag.graph_retrieval.IndexRegistry.load_current", return_value=index), \
             patch("app.rag.graph_retrieval.get_semantic_candidates", return_value=([cand_ent], {})), \
             patch("app.rag.graph_retrieval.get_ambiguous_document_sources", return_value=[]):
            res = coord.retrieve("paged evidence test")

        target_facts = [f for f in res.facts if f.fact_id == "fact_page2_target"]
        self.assertEqual(len(target_facts), 1)
        self.assertEqual(target_facts[0].business_depth, 1)
        from app.rag.citation_registry import stable_fact_key
        target_k = stable_fact_key(target_facts[0])
        path = next(p for p in res.trace.get("evidence_paths", []) if p.get("fact_key") == target_k)
        self.assertEqual(path["business_depth"], 1)

    def test_07_multiple_seeds_with_tight_candidate_budget_allocates_fairly(self):
        """When candidate budget is tight, slots are allocated fairly across seeds in stable order."""
        config = RetrievalConfig(
            max_business_depth=1,
            max_candidates_per_entity=5,
            max_total_candidates=6,
            semantic_score_threshold=-1.0,
        )
        coord = GraphRetrievalCoordinator(scope=self.scope, backend=self.backend, config=config)

        cand_A = SemanticCandidate("entity", "seed_A", 0.95, self.scope, "gen-1", "hA")
        cand_B = SemanticCandidate("entity", "seed_B", 0.90, self.scope, "gen-1", "hB")
        cand_C = SemanticCandidate("entity", "seed_C", 0.85, self.scope, "gen-1", "hC")

        def make_rows(prefix, count):
            return [{
                "row": {"id": 1000 + i, "fact_id": f"{prefix}_{i}", "source_node": prefix, "relation": "HAS",
                        "target_node": f"{prefix}_child_{i}", "evidence": f"{prefix} detail {i}", "status": "approved",
                        "source_doc": "doc.md", "chunk_id": f"c_{prefix}_{i}", "version": "1.0",
                        "source_entity_id": prefix, "target_entity_id": f"{prefix}_c{i}"},
                "s_id": prefix, "s_name": prefix, "s_kind": "Policy", "s_metadata": "{}",
                "t_id": f"{prefix}_c{i}", "t_name": f"{prefix}_child_{i}", "t_kind": "Rule", "t_metadata": "{}",
                "chunk_context": "Context", "direction": "forward", "seed_entity_id": prefix,
                "total_entity_facts": count,
            } for i in range(count)]

        rows_A = make_rows("seed_A", 5)
        rows_B = make_rows("seed_B", 5)
        rows_C = make_rows("seed_C", 5)

        index = self._make_mock_index([f"seed_A_{i}" for i in range(5)] +
                                      [f"seed_B_{i}" for i in range(5)] +
                                      [f"seed_C_{i}" for i in range(5)])

        tx = MagicMock()
        def mock_query(cypher, **kwargs):
            res = MagicMock()
            if cypher == VALIDATE_ENTITIES:
                res.data.return_value = [
                    {"entity_id": "seed_A", "name": "seed_A", "kind": "Policy"},
                    {"entity_id": "seed_B", "name": "seed_B", "kind": "Policy"},
                    {"entity_id": "seed_C", "name": "seed_C", "kind": "Policy"},
                ]
            elif cypher == BATCH_ENTITY_ADJACENCY:
                res.data.return_value = rows_A + rows_B + rows_C
            else:
                res.data.return_value = []
            return res

        tx.run.side_effect = mock_query

        with patch.object(Neo4jStore, "state", return_value={"ready": True, "generation": "gen-1", "revision": 1}), \
             patch.object(Neo4jStore, "read", side_effect=lambda fn, **kw: fn(tx)), \
             patch("app.rag.graph_retrieval.IndexRegistry.load_current", return_value=index), \
             patch("app.rag.graph_retrieval.get_semantic_candidates", return_value=([cand_A, cand_B, cand_C], {})), \
             patch("app.rag.graph_retrieval.get_ambiguous_document_sources", return_value=[]):
            res = coord.retrieve("fairness test")

        self.assertEqual(res.trace["stop_reason"], "candidate_budget")
        facts = res.facts
        self.assertLessEqual(len(facts), 6)
        prefixes = set(f.source_node for f in facts)
        self.assertGreaterEqual(len(prefixes), 2)

    def test_08_duplicate_facts_via_multiple_paths_preserves_shortest_depth(self):
        """Duplicate facts encountered via multiple paths keep shortest business depth and dedup properly."""
        config = RetrievalConfig(
            max_business_depth=2,
            max_candidates_per_entity=5,
            semantic_score_threshold=-1.0,
        )
        coord = GraphRetrievalCoordinator(scope=self.scope, backend=self.backend, config=config)

        cand_1 = SemanticCandidate("entity", "seed_1", 0.95, self.scope, "gen-1", "h1")
        cand_2 = SemanticCandidate("entity", "seed_2", 0.90, self.scope, "gen-1", "h2")

        shared_fact_row = {
            "id": 999, "fact_id": "fact_shared", "source_node": "Shared Node", "relation": "HAS_RULE",
            "target_node": "Shared Target", "evidence": "Shared Rule Detail", "status": "approved",
            "source_doc": "doc.md", "chunk_id": "c_shared", "version": "1.0",
            "source_entity_id": "shared_src", "target_entity_id": "shared_tgt"
        }

        row_seed1 = {
            "row": shared_fact_row,
            "s_id": "shared_src", "s_name": "Shared Node", "s_kind": "Policy", "s_metadata": "{}",
            "t_id": "shared_tgt", "t_name": "Shared Target", "t_kind": "Rule", "t_metadata": "{}",
            "chunk_context": "Context", "direction": "forward", "seed_entity_id": "seed_1",
            "total_entity_facts": 1,
        }
        row_seed2 = {
            "row": {"id": 100, "fact_id": "f_inter", "source_node": "Seed 2", "relation": "LEADS_TO",
                    "target_node": "Intermediate", "evidence": "Seed 2 leads to Intermediate", "status": "approved",
                    "source_doc": "doc.md", "chunk_id": "c_inter", "version": "1.0",
                    "source_entity_id": "seed_2", "target_entity_id": "ent_inter"},
            "s_id": "seed_2", "s_name": "Seed 2", "s_kind": "Policy", "s_metadata": "{}",
            "t_id": "ent_inter", "t_name": "Intermediate", "t_kind": "Concept", "t_metadata": "{}",
            "chunk_context": "Context", "direction": "forward", "seed_entity_id": "seed_2",
            "total_entity_facts": 1,
        }
        row_inter = {
            "row": shared_fact_row,
            "s_id": "shared_src", "s_name": "Shared Node", "s_kind": "Policy", "s_metadata": "{}",
            "t_id": "shared_tgt", "t_name": "Shared Target", "t_kind": "Rule", "t_metadata": "{}",
            "chunk_context": "Context", "direction": "forward", "seed_entity_id": "ent_inter",
            "total_entity_facts": 1,
        }

        index = self._make_mock_index(["fact_shared", "f_inter"])

        tx = MagicMock()
        def mock_query(cypher, **kwargs):
            res = MagicMock()
            if cypher == VALIDATE_ENTITIES:
                res.data.return_value = [
                    {"entity_id": "seed_1", "name": "Seed 1", "kind": "Policy"},
                    {"entity_id": "seed_2", "name": "Seed 2", "kind": "Policy"},
                ]
            elif cypher == BATCH_ENTITY_ADJACENCY:
                eids = kwargs.get("entity_ids", [])
                out = []
                if "seed_1" in eids:
                    out.append(row_seed1)
                if "seed_2" in eids:
                    out.append(row_seed2)
                if "ent_inter" in eids:
                    out.append(row_inter)
                res.data.return_value = out
            else:
                res.data.return_value = []
            return res

        tx.run.side_effect = mock_query

        with patch.object(Neo4jStore, "state", return_value={"ready": True, "generation": "gen-1", "revision": 1}), \
             patch.object(Neo4jStore, "read", side_effect=lambda fn, **kw: fn(tx)), \
             patch("app.rag.graph_retrieval.IndexRegistry.load_current", return_value=index), \
             patch("app.rag.graph_retrieval.get_semantic_candidates", return_value=([cand_1, cand_2], {})), \
             patch("app.rag.graph_retrieval.get_ambiguous_document_sources", return_value=[]):
            res = coord.retrieve("shortest depth test")

        shared_facts = [f for f in res.facts if f.fact_id == "fact_shared"]
        self.assertEqual(len(shared_facts), 1)
        self.assertEqual(shared_facts[0].business_depth, 1)
        target_k = stable_fact_key(shared_facts[0])
        path = next(p for p in res.trace.get("evidence_paths", []) if p.get("fact_key") == target_k)
        self.assertEqual(path["business_depth"], 1)

    def test_09_graph_generation_change_between_bfs_turns_raises_graph_consistency_error(self):
        """Graph generation change mid-traversal raises GraphConsistencyError."""
        config = RetrievalConfig(max_business_depth=2, semantic_score_threshold=-1.0)
        coord = GraphRetrievalCoordinator(scope=self.scope, backend=self.backend, config=config)
        cand = SemanticCandidate("entity", "ent_1", 0.95, self.scope, "gen-1", "h1")
        index = self._make_mock_index(["f1"])

        state_calls = [
            {"ready": True, "generation": "gen-1", "revision": 1},
            {"ready": True, "generation": "gen-2", "revision": 2},
        ]

        tx = MagicMock()
        tx.run.return_value.data.return_value = [{"entity_id": "ent_1", "name": "ent_1", "kind": "Policy"}]

        with patch.object(Neo4jStore, "state", side_effect=state_calls), \
             patch.object(Neo4jStore, "read", side_effect=lambda fn, **kw: fn(tx)), \
             patch("app.rag.graph_retrieval.IndexRegistry.load_current", return_value=index), \
             patch("app.rag.graph_retrieval.get_semantic_candidates", return_value=([cand], {})), \
             patch("app.rag.graph_retrieval.get_ambiguous_document_sources", return_value=[]):
            with self.assertRaises(GraphConsistencyError):
                coord.retrieve("consistency test")

    def test_10_disabled_bfs_strategy_uses_direct_semantic_facts(self):
        """When BFS is disabled (strategy='embedding_only'), semantic facts are retrieved directly at depth 0."""
        config = RetrievalConfig(strategy="embedding_only", semantic_score_threshold=-1.0)
        coord = GraphRetrievalCoordinator(scope=self.scope, backend=self.backend, config=config)
        cand_fact = SemanticCandidate("fact", "101", 0.92, self.scope, "gen-1", "h_fact")
        index = self._make_mock_index(["101"])

        fact_row = {
            "row": {"id": 101, "fact_id": "101", "source_node": "Leave Policy", "relation": "ALLOWS",
                    "target_node": "25 Days", "evidence": "25 days annual leave", "status": "approved",
                    "source_doc": "leave.md", "chunk_id": "c_leave", "version": "1.0",
                    "source_entity_id": "ent_leave", "target_entity_id": "ent_25"},
            "source_metadata": "{}", "target_metadata": "{}", "chunk_context": "Context"
        }

        tx = MagicMock()
        def mock_query(cypher, **kwargs):
            res = MagicMock()
            if cypher == HYDRATE_FACTS:
                res.data.return_value = [fact_row]
            else:
                res.data.return_value = []
            return res

        tx.run.side_effect = mock_query

        with patch.object(Neo4jStore, "state", return_value={"ready": True, "generation": "gen-1", "revision": 1}), \
             patch.object(Neo4jStore, "read", side_effect=lambda fn, **kw: fn(tx)), \
             patch("app.rag.graph_retrieval.IndexRegistry.load_current", return_value=index), \
             patch("app.rag.graph_retrieval.get_semantic_candidates", return_value=([cand_fact], {})), \
             patch("app.rag.graph_retrieval.get_ambiguous_document_sources", return_value=[]):
            res = coord.retrieve("leave allowance")

        self.assertEqual(res.trace["retrieval_strategy"], "embedding_only")
        bfs_turns = [t for t in res.trace.get("turns", []) if t.get("turn_type") == "bfs"]
        self.assertEqual(len(bfs_turns), 0)
        self.assertEqual(len(res.facts), 1)
        self.assertEqual(res.facts[0].fact_id, "101")
        path = res.trace.get("evidence_paths", [])[0]
        self.assertEqual(path["business_depth"], 0)
