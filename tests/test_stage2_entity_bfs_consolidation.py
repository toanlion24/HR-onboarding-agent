"""Test suite for Stage 2: Consolidating all Entity Expansions into BFS.

Validates:
1. Hydrate entity does not retrieve adjacent facts outside BFS.
2. Only valid entities are admitted into BFS as seeds.
3. Direct facts from embedding are depth 0; seed adjacent facts are depth 1; bridges are depth 2.
4. Shortest depth and provenance are preserved when a fact is reached via multiple paths.
5. Entity-only candidates with BFS enabled expand correctly; with BFS disabled yield 0 facts.
6. Fact-only candidates with BFS enabled expand endpoints; with BFS disabled yield direct facts only.
7. Mixed candidates expand correctly with shortest depth preserved.
8. Invalid or generic hub entity candidates are rejected from BFS seeding.
"""
import unittest
from unittest.mock import MagicMock, patch

import numpy as np

from app.rag.graph_retrieval import (
    BATCH_ENTITY_ADJACENCY,
    GraphRetrievalCoordinator,
    RetrievalConfig,
)
from app.rag.models import GraphFact
from app.rag.neo4j_store import Neo4jStore
from app.rag.retrieval_plan import Requirement
from app.rag.semantic_index import IndexRecord, SemanticIndex
from app.rag.semantic_linking import (
    HYDRATE_ENTITIES,
    HYDRATE_FACTS,
    VALIDATE_ENTITIES,
    SemanticCandidate,
    hydrate_semantic_candidates,
    validate_semantic_entities,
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


class Stage2EntityBFSConsolidationTests(unittest.TestCase):
    def setUp(self):
        self.backend = MockEncoder()
        self.scope = "hr-test-stage2"

    def _make_mock_index(self, fact_ids):
        # Create minimal index mock
        index = MagicMock()
        index.fact_vectors = np.ones((len(fact_ids), 32), dtype=np.float32) / np.sqrt(32)
        index.fact_records = [
            IndexRecord(i, "fact", fid, self.scope, "gen-1", f"h_{fid}", f"text {fid}")
            for i, fid in enumerate(fact_ids)
        ]
        index.fact_rows_by_identity = {fid: [i] for i, fid in enumerate(fact_ids)}
        return index

    def test_01_hydrate_entity_does_not_call_hydrate_entities_query(self):
        tx = MagicMock()
        tx.run.return_value.data.return_value = [
            {"entity_id": "ent_holiday", "name": "Holiday Policy", "kind": "Policy"}
        ]

        cand_ent = SemanticCandidate("entity", "ent_holiday", 0.95, self.scope, "gen-1", "h1")
        facts, trace = hydrate_semantic_candidates([cand_ent], tx, scope=self.scope, ambiguous_sources=[])

        # Must NOT return facts from entity hydration
        self.assertEqual(len(facts), 0)
        self.assertEqual(trace["hydrated_entities_facts"], 0)
        self.assertIn("ent_holiday", trace["valid_entity_seeds"])

        # tx.run must have called VALIDATE_ENTITIES, never HYDRATE_ENTITIES
        calls = [call[0][0] for call in tx.run.call_args_list]
        self.assertIn(VALIDATE_ENTITIES, calls)
        self.assertNotIn(HYDRATE_ENTITIES, calls)

    def test_02_entity_only_candidates_with_bfs_enabled(self):
        coord = GraphRetrievalCoordinator(
            scope=self.scope,
            backend=self.backend,
            config=RetrievalConfig(max_business_depth=2, strategy="embedding_bfs", semantic_score_threshold=-1.0),
        )
        cand_ent = SemanticCandidate("entity", "ent_pension", 0.90, self.scope, "gen-1", "h1")
        index = self._make_mock_index(["101", "102"])

        fact_depth1 = {
            "row": {"id": 101, "fact_id": "101", "source_node": "Pension Scheme", "relation": "PROVIDES",
                    "target_node": "Employer Match", "evidence": "Matches up to 5%", "status": "approved",
                    "source_doc": "pension.md", "chunk_id": "c1", "version": "1.0",
                    "source_entity_id": "ent_pension", "target_entity_id": "ent_match"},
            "s_id": "ent_pension", "s_name": "Pension Scheme", "s_kind": "Policy", "s_metadata": "{}",
            "t_id": "ent_match", "t_name": "Employer Match", "t_kind": "Benefit", "t_metadata": "{}",
            "chunk_context": "Context 1", "direction": "forward", "seed_entity_id": "ent_pension",
        }
        fact_depth2 = {
            "row": {"id": 102, "fact_id": "102", "source_node": "Employer Match", "relation": "REQUIRES",
                    "target_node": "Probation Pass", "evidence": "Requires passing probation", "status": "approved",
                    "source_doc": "pension.md", "chunk_id": "c2", "version": "1.0",
                    "source_entity_id": "ent_match", "target_entity_id": "ent_probation"},
            "s_id": "ent_match", "s_name": "Employer Match", "s_kind": "Benefit", "s_metadata": "{}",
            "t_id": "ent_probation", "t_name": "Probation Pass", "t_kind": "Requirement", "t_metadata": "{}",
            "chunk_context": "Context 2", "direction": "forward", "seed_entity_id": "ent_match",
        }

        tx = MagicMock()
        def mock_query(cypher, **kwargs):
            res = MagicMock()
            if cypher == VALIDATE_ENTITIES:
                res.data.return_value = [{"entity_id": "ent_pension", "name": "Pension Scheme", "kind": "Policy"}]
            elif cypher == BATCH_ENTITY_ADJACENCY:
                eids = kwargs.get("entity_ids", [])
                if "ent_pension" in eids:
                    res.data.return_value = [fact_depth1]
                elif "ent_match" in eids:
                    res.data.return_value = [fact_depth2]
                else:
                    res.data.return_value = []
            else:
                res.data.return_value = []
            return res

        tx.run.side_effect = mock_query

        with patch.object(Neo4jStore, "state", return_value={"ready": True, "generation": "gen-1", "revision": 1}), \
             patch.object(Neo4jStore, "read", side_effect=lambda fn, **kw: fn(tx)), \
             patch("app.rag.graph_retrieval.IndexRegistry.load_current", return_value=index), \
             patch("app.rag.graph_retrieval.get_semantic_candidates", return_value=([cand_ent], {})), \
             patch("app.rag.graph_retrieval.get_ambiguous_document_sources", return_value=[]):
            res = coord.retrieve("pension match details")

        # Entity-only candidates with BFS expanded depth 1 and depth 2
        facts_by_id = {f.fact_id: f for f in res.facts}
        self.assertIn("101", facts_by_id)
        self.assertEqual(facts_by_id["101"].business_depth, 1)
        self.assertEqual(facts_by_id["101"].retrieval_path, "neo4j_bfs")

        self.assertIn("102", facts_by_id)
        self.assertEqual(facts_by_id["102"].business_depth, 2)
        self.assertEqual(facts_by_id["102"].retrieval_path, "neo4j_bfs")

    def test_03_entity_only_candidates_with_bfs_disabled_returns_zero_facts(self):
        coord = GraphRetrievalCoordinator(
            scope=self.scope,
            backend=self.backend,
            config=RetrievalConfig(max_business_depth=2, strategy="embedding_only", semantic_score_threshold=-1.0),
        )
        cand_ent = SemanticCandidate("entity", "ent_pension", 0.90, self.scope, "gen-1", "h1")
        index = self._make_mock_index([])

        tx = MagicMock()
        tx.run.return_value.data.return_value = [{"entity_id": "ent_pension", "name": "Pension Scheme", "kind": "Policy"}]

        with patch.object(Neo4jStore, "state", return_value={"ready": True, "generation": "gen-1", "revision": 1}), \
             patch.object(Neo4jStore, "read", side_effect=lambda fn, **kw: fn(tx)), \
             patch("app.rag.graph_retrieval.IndexRegistry.load_current", return_value=index), \
             patch("app.rag.graph_retrieval.get_semantic_candidates", return_value=([cand_ent], {})), \
             patch("app.rag.graph_retrieval.get_ambiguous_document_sources", return_value=[]):
            res = coord.retrieve("pension match details")

        # When BFS is disabled, entity candidates are NOT expanded outside BFS -> 0 facts
        self.assertEqual(len(res.facts), 0)
        self.assertEqual(len(res.selected_facts), 0)

    def test_04_fact_only_candidates_with_bfs_disabled(self):
        coord = GraphRetrievalCoordinator(
            scope=self.scope,
            backend=self.backend,
            config=RetrievalConfig(max_business_depth=2, strategy="embedding_only", semantic_score_threshold=-1.0),
        )
        cand_fact = SemanticCandidate("fact", "201", 0.95, self.scope, "gen-1", "h1")
        index = self._make_mock_index(["201"])

        hydrated_fact = {
            "row": {"id": 201, "fact_id": "201", "source_node": "Holiday Policy", "relation": "PROVIDES",
                    "target_node": "38 Days", "evidence": "All staff get 38 days holiday.", "status": "approved",
                    "source_doc": "holiday.md", "chunk_id": "c1", "version": "1.0",
                    "source_entity_id": "ent_holiday", "target_entity_id": "ent_38days"},
            "s_id": "ent_holiday", "s_name": "Holiday Policy", "s_kind": "Policy", "source_metadata": "{}",
            "t_id": "ent_38days", "t_name": "38 Days", "t_kind": "Concept", "target_metadata": "{}",
            "chunk_context": "Holiday context",
        }

        tx = MagicMock()
        def mock_query(cypher, **kwargs):
            res = MagicMock()
            if cypher == HYDRATE_FACTS:
                res.data.return_value = [hydrated_fact]
            else:
                res.data.return_value = []
            return res

        tx.run.side_effect = mock_query

        with patch.object(Neo4jStore, "state", return_value={"ready": True, "generation": "gen-1", "revision": 1}), \
             patch.object(Neo4jStore, "read", side_effect=lambda fn, **kw: fn(tx)), \
             patch("app.rag.graph_retrieval.IndexRegistry.load_current", return_value=index), \
             patch("app.rag.graph_retrieval.get_semantic_candidates", return_value=([cand_fact], {})), \
             patch("app.rag.graph_retrieval.get_ambiguous_document_sources", return_value=[]):
            res = coord.retrieve("holiday entitlement")

        # Returns direct fact only, depth 0
        self.assertEqual(len(res.facts), 1)
        self.assertEqual(res.facts[0].fact_id, "201")
        self.assertEqual(res.facts[0].business_depth, 0)
        self.assertEqual(res.facts[0].retrieval_path, "neo4j_semantic_fact")

    def test_05_mixed_candidates_preserves_shortest_depth(self):
        coord = GraphRetrievalCoordinator(
            scope=self.scope,
            backend=self.backend,
            config=RetrievalConfig(max_business_depth=2, strategy="embedding_bfs", semantic_score_threshold=-1.0),
        )
        cand_fact = SemanticCandidate("fact", "301", 0.95, self.scope, "gen-1", "h1")
        cand_ent = SemanticCandidate("entity", "ent_cycle", 0.88, self.scope, "gen-1", "h2")
        index = self._make_mock_index(["301", "302"])

        # Fact 301 is direct embedding fact: Cycle Scheme -> £1000 limit
        fact_301 = {
            "row": {"id": 301, "fact_id": "301", "source_node": "Cycle Scheme", "relation": "HAS_LIMIT",
                    "target_node": "£1000", "evidence": "Limit £1000.", "status": "approved",
                    "source_doc": "cycle.md", "chunk_id": "c1", "version": "1.0",
                    "source_entity_id": "ent_cycle", "target_entity_id": "ent_1000"},
            "s_id": "ent_cycle", "s_name": "Cycle Scheme", "s_kind": "Policy", "source_metadata": "{}",
            "t_id": "ent_1000", "t_name": "£1000", "t_kind": "Value", "target_metadata": "{}",
            "chunk_context": "Cycle context",
        }

        # BFS expanding ent_cycle also finds fact 301 (at depth 1) AND fact 302 (at depth 1)
        fact_301_bfs = dict(fact_301)
        fact_301_bfs["seed_entity_id"] = "ent_cycle"
        fact_301_bfs["direction"] = "forward"

        fact_302_bfs = {
            "row": {"id": 302, "fact_id": "302", "source_node": "Cycle Scheme", "relation": "MANAGED_BY",
                    "target_node": "People Team", "evidence": "Managed by People Team.", "status": "approved",
                    "source_doc": "cycle.md", "chunk_id": "c2", "version": "1.0",
                    "source_entity_id": "ent_cycle", "target_entity_id": "ent_people_team"},
            "s_id": "ent_cycle", "s_name": "Cycle Scheme", "s_kind": "Policy", "s_metadata": "{}",
            "t_id": "ent_people_team", "t_name": "People Team", "t_kind": "Role", "t_metadata": "{}",
            "chunk_context": "People context", "direction": "forward", "seed_entity_id": "ent_cycle",
        }

        tx = MagicMock()
        def mock_query(cypher, **kwargs):
            res = MagicMock()
            if cypher == HYDRATE_FACTS:
                res.data.return_value = [fact_301]
            elif cypher == VALIDATE_ENTITIES:
                res.data.return_value = [{"entity_id": "ent_cycle", "name": "Cycle Scheme", "kind": "Policy"}]
            elif cypher == BATCH_ENTITY_ADJACENCY:
                res.data.return_value = [fact_301_bfs, fact_302_bfs]
            else:
                res.data.return_value = []
            return res

        tx.run.side_effect = mock_query

        with patch.object(Neo4jStore, "state", return_value={"ready": True, "generation": "gen-1", "revision": 1}), \
             patch.object(Neo4jStore, "read", side_effect=lambda fn, **kw: fn(tx)), \
             patch("app.rag.graph_retrieval.IndexRegistry.load_current", return_value=index), \
             patch("app.rag.graph_retrieval.get_semantic_candidates", return_value=([cand_fact, cand_ent], {})), \
             patch("app.rag.graph_retrieval.get_ambiguous_document_sources", return_value=[]):
            res = coord.retrieve("Cycle to work scheme")

        facts_by_id = {f.fact_id: f for f in res.facts}
        # Fact 301 was found both as direct fact (depth 0) and via BFS (depth 1) -> shortest depth 0 preserved!
        self.assertEqual(facts_by_id["301"].business_depth, 0)
        self.assertEqual(facts_by_id["301"].retrieval_path, "neo4j_semantic_fact")

        # Fact 302 was found via BFS depth 1 -> depth 1
        self.assertEqual(facts_by_id["302"].business_depth, 1)
        self.assertEqual(facts_by_id["302"].retrieval_path, "neo4j_bfs")

    def test_06_generic_hub_and_invalid_entities_rejected_from_bfs_seeds(self):
        coord = GraphRetrievalCoordinator(
            scope=self.scope,
            backend=self.backend,
            config=RetrievalConfig(max_business_depth=2, strategy="embedding_bfs", semantic_score_threshold=-1.0),
        )
        # Hub entity ("Employee") and non-existent entity
        cand_hub = SemanticCandidate("entity", "ent_employee", 0.99, self.scope, "gen-1", "h1")
        cand_ghost = SemanticCandidate("entity", "ent_nonexistent", 0.85, self.scope, "gen-1", "h2")
        index = self._make_mock_index([])

        tx = MagicMock()
        def mock_query(cypher, **kwargs):
            res = MagicMock()
            if cypher == VALIDATE_ENTITIES:
                # Employee is returned from DB, but its name "Employee" is a generic hub!
                # ent_nonexistent is not returned at all
                res.data.return_value = [{"entity_id": "ent_employee", "name": "Employee", "kind": "Role"}]
            else:
                res.data.return_value = []
            return res

        tx.run.side_effect = mock_query

        with patch.object(Neo4jStore, "state", return_value={"ready": True, "generation": "gen-1", "revision": 1}), \
             patch.object(Neo4jStore, "read", side_effect=lambda fn, **kw: fn(tx)), \
             patch("app.rag.graph_retrieval.IndexRegistry.load_current", return_value=index), \
             patch("app.rag.graph_retrieval.get_semantic_candidates", return_value=([cand_hub, cand_ghost], {})), \
             patch("app.rag.graph_retrieval.get_ambiguous_document_sources", return_value=[]):
            res = coord.retrieve("employee questions")

        # Both entities must be rejected -> no seeds -> 0 facts
        self.assertEqual(len(res.trace["seeds"]), 0)
        self.assertEqual(len(res.facts), 0)
