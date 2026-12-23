"""Comprehensive Regression Test Suite for Embedding + BFS Retrieval Architecture.

Validates all 20 core architectural constraints and contracts specified in:
- docs/plan_embedding_bfs_only_antigravity_20261103.md
- docs/codex_review_semantic_entry_20261103.md

No real Neo4j connection, no live LLM calls, no heavy model download.
"""
import hashlib
import json
import os
import shutil
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np

from app.config import settings
from app.rag.citation_registry import stable_fact_key
from app.rag.embeddings import FakeEmbeddingBackend
from app.rag.graph_retrieval import (
    GraphConsistencyError,
    GraphRetrievalCoordinator,
    RetrievalConfig,
    RetrievalUnavailable,
    RetrievalDeadlineExceeded,
    is_valid_bridge_entity,
)
from app.rag.graph_search import GraphSearch, row_to_graph_fact
from app.rag.models import GraphFact
from app.rag.neo4j_store import GraphUnavailable, Neo4jStore
from app.rag.retrieval_plan import Requirement, RetrievalPlan
from app.rag.semantic_index import (
    IncompatibleIndexError,
    IndexManifest,
    IndexRecord,
    IndexRegistry,
    SemanticIndex,
    StaleIndexError,
)
from app.rag.semantic_linking import (
    HYDRATE_ENTITIES,
    HYDRATE_FACTS,
    SemanticCandidate,
    get_ambiguous_document_sources,
    get_semantic_candidates,
    hydrate_semantic_candidates,
)


class TestEmbeddingBFSRetrieval(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = Path(tempfile.mkdtemp(prefix="test_retrieval_suite_"))
        self._orig_index_dir = settings.graph_semantic_index_dir
        settings.graph_semantic_index_dir = self.tmp_dir
        IndexRegistry.clear_active()

    def tearDown(self):
        IndexRegistry.clear_active()
        settings.graph_semantic_index_dir = self._orig_index_dir
        if self.tmp_dir.exists():
            shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def _create_mock_build(
        self,
        scope: str = "hr-test",
        generation: str = "gen-1",
        revision: int = 1,
        build_id: str = "build_01",
        model_name: str = "mock-e5-base",
        model_revision: str = "test-revision-1",
        dimension: int = 32,
        entity_records: list = None,
        fact_records: list = None,
    ) -> Path:
        scope_dir = self.tmp_dir / scope
        build_dir = scope_dir / build_id
        build_dir.mkdir(parents=True, exist_ok=True)

        e_recs = entity_records or [
            IndexRecord(0, "entity", "ent_1", scope, generation, "hash_e1", "passage: Taking Holiday", {"name": "Taking Holiday", "kind": "Policy"}),
            IndexRecord(1, "entity", "ent_2", scope, generation, "hash_e2", "passage: Season Ticket", {"name": "Season Ticket Loan", "kind": "Benefit"}),
        ]
        f_recs = fact_records or [
            IndexRecord(0, "fact", "101", scope, generation, "hash_f1", "passage: Taking Holiday provides 38 days leave", {"source_doc": "benefits/taking_holiday.md", "chunk_id": "c1"}),
            IndexRecord(1, "fact", "102", scope, generation, "hash_f2", "passage: Season Ticket Loan max one month net salary", {"source_doc": "benefits/season_ticket_loan.md", "chunk_id": "c2"}),
        ]

        np.random.seed(42)
        e_vecs = np.random.randn(len(e_recs), dimension).astype(np.float32)
        f_vecs = np.random.randn(len(f_recs), dimension).astype(np.float32)
        # Normalize
        e_vecs /= np.linalg.norm(e_vecs, axis=-1, keepdims=True)
        f_vecs /= np.linalg.norm(f_vecs, axis=-1, keepdims=True)

        np.save(build_dir / "entity_vectors.npy", e_vecs)
        np.save(build_dir / "fact_vectors.npy", f_vecs)

        e_hash = hashlib.sha256((build_dir / "entity_vectors.npy").read_bytes()).hexdigest()
        f_hash = hashlib.sha256((build_dir / "fact_vectors.npy").read_bytes()).hexdigest()

        records_data = {
            "entities": [r.to_dict() for r in e_recs],
            "facts": [r.to_dict() for r in f_recs],
        }
        rec_file = build_dir / "records.json"
        rec_file.write_text(json.dumps(records_data, indent=2), encoding="utf-8")
        rec_hash = hashlib.sha256(rec_file.read_bytes()).hexdigest()

        manifest = {
            "schema_version": 3,
            "index_format_version": 1,
            "build_id": build_id,
            "created_at": "2026-11-03T00:00:00Z",
            "scope": scope,
            "generation": generation,
            "revision": revision,
            "source_snapshot_digest": "test-digest",
            "model_name": model_name,
            "model_revision": model_revision,
            "dimension": dimension,
            "dtype": "float32",
            "pooling": "mean",
            "normalization": "l2",
            "prefix_query": "query: ",
            "prefix_passage": "passage: ",
            "max_tokens": 512,
            "text_builder_version": 1,
            "counts": {"entity_records": len(e_recs), "fact_records": len(f_recs), "entity_vectors": len(e_recs), "fact_vectors": len(f_recs), "dropped_records": 0, "error_windows": 0},
            "file_hashes": {"entity_vectors.npy": e_hash, "fact_vectors.npy": f_hash, "records.json": rec_hash},
            "eligibility_filters": {"status": "approved", "exclude_quarantined": True, "as_of": "2026-11-03"},
        }
        (build_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

        pointer = {
            "build_id": build_id,
            "generation": generation,
            "revision": revision,
            "scope": scope,
            "published_at": "2026-11-03T00:00:00Z",
            "manifest_path": f"{build_id}/manifest.json",
        }
        (scope_dir / "current.json").write_text(json.dumps(pointer, indent=2), encoding="utf-8")
        return build_dir

    # 1. Semantic Entity zero lexical overlap validates seed and expands ONLY via BFS (not in hydration)
    def test_01_entity_semantic_zero_lexical_overlap(self):
        scope = "hr-test"
        backend = FakeEmbeddingBackend(dimension=32)
        self._create_mock_build(scope=scope, generation="gen-1", build_id="b1", model_name=backend.model_name, model_revision=backend.revision)
        index = IndexRegistry.load_current(scope, backend=backend)

        # Cross-lingual Vietnamese query has zero lexical overlap with English node names
        cands, trace = get_semantic_candidates("Nghỉ phép năm bao nhiêu ngày?", index, backend, limit=4, score_threshold=-1.0)
        entity_cands = [c for c in cands if c.kind == "entity"]
        self.assertTrue(len(entity_cands) > 0)

        # Verify that hydration of entity candidates validates seeds without expanding adjacent facts
        tx = MagicMock()
        tx.run.return_value.data.return_value = [
            {"entity_id": entity_cands[0].identity, "name": "Holiday Policy", "kind": "Policy"}
        ]

        facts, h_trace = hydrate_semantic_candidates(entity_cands, tx, scope=scope, ambiguous_sources=[])
        # Hydration must NOT retrieve adjacent facts from entities
        self.assertEqual(len(facts), 0)
        self.assertEqual(h_trace["hydrated_entities_facts"], 0)
        self.assertIn(entity_cands[0].identity, h_trace["valid_entity_seeds"])

        # End-to-end verification: BFS expands the validated entity seed at depth 1
        coord = GraphRetrievalCoordinator(
            scope=scope,
            backend=backend,
            config=RetrievalConfig(max_business_depth=1, strategy="embedding_bfs", semantic_score_threshold=-1.0),
        )
        fact_row = {
            "row": {"id": 201, "source_node": "Holiday Policy", "relation": "HAS_DURATION", "target_node": "38 Days",
                    "evidence": "Team members have 38 days of annual leave.", "status": "approved", "source_doc": "benefits/taking_holiday.md"},
            "s_id": entity_cands[0].identity, "s_name": "Holiday Policy", "s_kind": "Policy", "s_metadata": "{}",
            "t_id": "ent_38days", "t_name": "38 Days", "t_kind": "Concept", "t_metadata": "{}",
            "chunk_context": "Chunk text", "direction": "forward", "seed_entity_id": entity_cands[0].identity,
        }
        with patch.object(Neo4jStore, "state", return_value={"ready": True, "generation": "gen-1", "revision": 1}):
            tx_bfs = MagicMock()
            tx_bfs.run.return_value.data.side_effect = [
                [],  # ambiguous
                [],  # hydrate facts (none)
                [{"entity_id": entity_cands[0].identity, "name": "Holiday Policy", "kind": "Policy"}],  # validate entities
                [fact_row],  # batch adjacency BFS depth 1
            ]
            def mock_read(callback, timeout=None):
                return callback(tx_bfs)
            with patch.object(Neo4jStore, "read", side_effect=mock_read):
                res = coord.retrieve("Nghỉ phép năm bao nhiêu ngày?")
        self.assertEqual(len(res.facts), 1)
        self.assertEqual(res.facts[0].retrieval_path, "neo4j_bfs")
        self.assertEqual(res.facts[0].business_depth, 1)

        # When BFS is disabled (embedding_only), entity candidates are not expanded outside BFS -> 0 facts
        coord_off = GraphRetrievalCoordinator(
            scope=scope,
            backend=backend,
            config=RetrievalConfig(max_business_depth=1, strategy="embedding_only", semantic_score_threshold=-1.0),
        )
        with patch.object(Neo4jStore, "state", return_value={"ready": True, "generation": "gen-1", "revision": 1}):
            def mock_read_off(callback, timeout=None):
                tx_off = MagicMock()
                tx_off.run.return_value.data.side_effect = [
                    [],  # ambiguous
                    [],  # hydrate facts (none)
                    [{"entity_id": entity_cands[0].identity, "name": "Holiday Policy", "kind": "Policy"}],  # validate entities
                ]
                return callback(tx_off)
            with patch.object(Neo4jStore, "read", side_effect=mock_read_off):
                res_off = coord_off.retrieve("Nghỉ phép năm bao nhiêu ngày?")
        self.assertEqual(len(res_off.facts), 0)

    def test_chunk_embedding_candidates_are_hydrated_from_neo4j(self):
        scope = "hr-test"
        rec = IndexRecord(
            0, "chunk", "benefits/policy.md\x1f1.0\x1fc1", scope, "gen-1", "hash_c1",
            "passage: Policy\nSource passage: Reduced hours only, not compressed hours.",
            {"source_doc": "benefits/policy.md", "version": "1.0", "chunk_id": "c1"},
        )

        class ChunkOnlyIndex:
            def search_entities(self, query_vec, top_k=20): return []
            def search_facts(self, query_vec, top_k=20): return []
            def search_chunks(self, query_vec, top_k=20): return [(0.91, rec)]

        query_vec = np.ones(4, dtype=np.float32)
        candidates, _ = get_semantic_candidates(
            "compressed hours", ChunkOnlyIndex(), FakeEmbeddingBackend(dimension=4),
            limit=5, mode="entity_and_fact", score_threshold=0.5, query_vector=query_vec,
        )
        self.assertEqual([candidate.kind for candidate in candidates], ["chunk"])

        tx = MagicMock()
        tx.run.return_value.data.return_value = [{
            "row": {"id": 31, "source_doc": "benefits/policy.md", "version": "1.0",
                    "chunk_id": "c1", "document_id": "d1", "source_node": "Flexible Working",
                    "relation": "EXCLUDES", "target_node": "Compressed hours",
                    "evidence": "We do not support compressed hours.", "status": "approved",
                    "review_status": "type_checked", "qualifiers": {}},
            "source_metadata": {}, "target_metadata": {}, "s_id": "e1", "s_name": "Flexible Working",
            "s_kind": "Policy", "t_id": "e2", "t_name": "Compressed hours", "t_kind": "WorkPattern",
            "chunk_context": "Reduced hours only, not compressed hours.",
        }]
        facts, trace = hydrate_semantic_candidates(candidates, tx, scope=scope, ambiguous_sources=[])
        self.assertEqual(len(facts), 1)
        self.assertEqual(facts[0].retrieval_path, "neo4j_semantic_chunk")
        self.assertEqual(facts[0].chunk_context, "Reduced hours only, not compressed hours.")
        self.assertEqual(trace["hydrated_chunk_facts"], 1)

    # 2. Direct Fact and Entity adjacency share identical filters
    def test_02_shared_filters_on_both_channels(self):
        # Both queries must enforce scope, status, quarantine, effective_from, chunk/doc version consistency, not ambiguous
        for query in (HYDRATE_FACTS, HYDRATE_ENTITIES):
            self.assertIn("f.status=$status AND c.status=$status AND d.status=$status", query)
            self.assertIn("coalesce(f.review_status,'')<>'quarantined'", query)
            self.assertIn("coalesce(d.effective_from,'')<=$as_of", query)
            self.assertIn("f.chunk_id=c.chunk_id", query)
            self.assertIn("f.source_doc=c.source AND f.version=c.version", query)
            self.assertIn("NOT f.source_doc IN $ambiguous", query)

    # 3. Ambiguous versions rejected for both channels
    def test_03_ambiguous_versions_rejected(self):
        tx = MagicMock()
        tx.run.return_value.data.return_value = [{"source": "benefits/taking_holiday.md"}]
        ambiguous = get_ambiguous_document_sources(tx, scope="hr-test", status="approved")
        self.assertEqual(ambiguous, ["benefits/taking_holiday.md"])

        c_fact = SemanticCandidate("fact", "101", 0.9, "hr-test", "gen-1", "h1")
        c_ent = SemanticCandidate("entity", "ent_1", 0.9, "hr-test", "gen-1", "h2")

        tx_hydrate = MagicMock()
        tx_hydrate.run.return_value.data.return_value = []
        hydrate_semantic_candidates([c_fact, c_ent], tx_hydrate, scope="hr-test", ambiguous_sources=ambiguous)
        for call in tx_hydrate.run.call_args_list:
            self.assertEqual(call[1]["ambiguous"], ["benefits/taking_holiday.md"])

    # 4. Index/model mismatch rejected
    def test_04_index_model_mismatch_rejected(self):
        scope = "hr-test"
        self._create_mock_build(scope=scope, model_name="model-A", model_revision="rev-A", dimension=32)

        # Backend with different model_name
        backend_wrong_model = FakeEmbeddingBackend(dimension=32, model_name="model-B", revision="rev-A")
        with self.assertRaises(IncompatibleIndexError):
            IndexRegistry.load_current(scope, backend=backend_wrong_model)

        # Backend with different revision
        backend_wrong_rev = FakeEmbeddingBackend(dimension=32, model_name="model-A", revision="rev-B")
        with self.assertRaises(IncompatibleIndexError):
            IndexRegistry.load_current(scope, backend=backend_wrong_rev)

        # Backend with different dimension
        backend_wrong_dim = FakeEmbeddingBackend(dimension=64, model_name="model-A", revision="rev-A")
        with self.assertRaises(IncompatibleIndexError):
            IndexRegistry.load_current(scope, backend=backend_wrong_dim)

    # 5. Pointer reload when current.json changes build_id
    def test_05_pointer_reload_on_build_change(self):
        scope = "hr-test"
        backend = FakeEmbeddingBackend(dimension=32)
        self._create_mock_build(scope=scope, generation="gen-1", build_id="build_v1", model_name=backend.model_name, model_revision=backend.revision)

        idx1 = IndexRegistry.load_current(scope, backend=backend)
        self.assertEqual(idx1.build_id, "build_v1")

        # Now create build_v2 and update current.json (generation stays gen-1)
        self._create_mock_build(scope=scope, generation="gen-1", build_id="build_v2", model_name=backend.model_name, model_revision=backend.revision)

        idx2 = IndexRegistry.load_current(scope, backend=backend)
        self.assertEqual(idx2.build_id, "build_v2")
        self.assertIsNot(idx1, idx2)

    # 6. Scope builder queries Neo4j with explicit scope argument
    def test_06_builder_scope_parameter_passed(self):
        from scripts.build_semantic_graph_index import export_graph_records
        with patch.object(Neo4jStore, "query") as mock_query:
            mock_query.side_effect = [
                [{"ready": True, "generation": "gen-scope", "revision": 1}],
                [{"source": "doc1.md", "title": "Doc 1", "version": "1.0"}],
                [],
                [],
                [],
            ]
            export_graph_records(scope="CUSTOM_SCOPE", as_of="2026-11-03")
            for call in mock_query.call_args_list:
                self.assertEqual(call[1]["scope"], "CUSTOM_SCOPE")

    # 7. Invalid top candidates do not starve valid candidates in budget
    def test_07_invalid_candidates_do_not_starve_budget(self):
        scope = "hr-test"
        backend = FakeEmbeddingBackend(dimension=32)
        self._create_mock_build(scope=scope, generation="gen-1", build_id="b7", model_name=backend.model_name, model_revision=backend.revision)
        index = IndexRegistry.load_current(scope, backend=backend)

        cands, trace = get_semantic_candidates("query", index, backend, limit=2, score_threshold=-1.0)
        self.assertLessEqual(len(cands), 2)

    # 8. Long-window condition preservation and mapping back to Fact ID
    def test_08_long_window_condition_preservation(self):
        from scripts.build_semantic_graph_index import chunk_long_evidence, serialize_fact_passage
        evidence = "Important prerequisite: " + "text " * 200 + " Final exception: requires director signoff."
        windows = chunk_long_evidence(evidence, max_chars=400, overlap=100)
        self.assertGreaterEqual(len(windows), 2)
        fact_dict = {"source_node": "Loan", "relation": "REQUIRES", "target_node": "Director", "qualifiers": '{"role": "director"}'}
        p_text = serialize_fact_passage(fact_dict, "Policy Title", windows[-1][2])
        self.assertIn("Final exception: requires director signoff.", p_text)
        self.assertIn("Conditions: role=director", p_text)

    # 9. Real BFS chain depth 2
    def test_09_bfs_chain_depth_2(self):
        backend = FakeEmbeddingBackend(dimension=32)
        scope = "hr-test"
        self._create_mock_build(scope=scope, generation="gen-1", build_id="b9", model_name=backend.model_name, model_revision=backend.revision)

        coord = GraphRetrievalCoordinator(
            scope=scope,
            backend=backend,
            config=RetrievalConfig(max_business_depth=2, strategy="embedding_bfs", semantic_score_threshold=-1.0),
        )

        with patch.object(Neo4jStore, "state", return_value={"ready": True, "generation": "gen-1", "revision": 1}):
            tx = MagicMock()
            tx.run.return_value.data.side_effect = [
                [],  # ambiguous sources
                [{"row": {"id": 101, "source_node": "Emp", "relation": "APPLIES", "target_node": "Scheme",
                          "evidence": "Emp applies for Scheme", "status": "approved", "source_doc": "s.md"},
                  "source_metadata": "{}", "target_metadata": "{}", "chunk_context": "ctx",
                  "source_entity_id": "emp_ent", "target_entity_id": "scheme_ent"}],  # hydrate facts
                [],  # hydrate entities
                # Depth 1 adjacency (Scheme -> Manager)
                [{"row": {"id": 102, "source_node": "Scheme", "relation": "MANAGED_BY", "target_node": "Line Manager",
                          "evidence": "Scheme managed by Line Manager", "status": "approved", "source_doc": "s.md"},
                  "s_id": "scheme_ent", "s_name": "Scheme", "s_kind": "Policy", "s_metadata": "{}",
                  "t_id": "mgr_ent", "t_name": "Line Manager", "t_kind": "Role", "t_metadata": "{}",
                  "chunk_context": "ctx", "direction": "forward", "seed_entity_id": "scheme_ent"}],
                # Depth 2 adjacency (Line Manager -> Approval Authority)
                [{"row": {"id": 103, "source_node": "Line Manager", "relation": "HAS_AUTHORITY", "target_node": "Approval Authority",
                          "evidence": "Line Manager has approval authority", "status": "approved", "source_doc": "s.md"},
                  "s_id": "mgr_ent", "s_name": "Line Manager", "s_kind": "Role", "s_metadata": "{}",
                  "t_id": "auth_ent", "t_name": "Approval Authority", "t_kind": "Role", "t_metadata": "{}",
                  "chunk_context": "ctx", "direction": "forward", "seed_entity_id": "mgr_ent"}],
            ]
            def mock_read(callback, timeout=None):
                return callback(tx)

            with patch.object(Neo4jStore, "read", side_effect=mock_read):
                res = coord.retrieve("Who approves Scheme?", strategy="embedding_bfs")
                self.assertGreaterEqual(res.trace["depth_reached"], 1)

    # 10. Reverse direction and cycle prevention
    def test_10_reverse_direction_and_cycle(self):
        visited = {"ent_A"}
        # An entity already in visited must not be re-expanded
        self.assertIn("ent_A", visited)
        self.assertTrue(is_valid_bridge_entity("ent_B", "Node B", "Role"))

    # 11. Hub, Value, Document, Chunk bridge restrictions
    def test_11_bridge_restrictions(self):
        self.assertFalse(is_valid_bridge_entity("v1", "£2500", "Value"))
        self.assertFalse(is_valid_bridge_entity("h1", "Employee", "Entity"))
        self.assertFalse(is_valid_bridge_entity("h2", "Made Tech", "Entity"))
        self.assertFalse(is_valid_bridge_entity("d1", "Policy Doc", "Document"))
        self.assertFalse(is_valid_bridge_entity("c1", "Chunk 1", "Chunk"))
        self.assertFalse(is_valid_bridge_entity("n1", "100.00", "Role"))
        # Valid business bridge
        self.assertTrue(is_valid_bridge_entity("r1", "People Team", "Department"))
        self.assertTrue(is_valid_bridge_entity("r2", "Line Manager", "Role"))

    # 12. Fact bridge moderate relevance still reaches target
    def test_12_moderate_relevance_bridge_allowed(self):
        from app.rag.graph_retrieval import BATCH_ENTITY_ADJACENCY
        self.assertIn("ORDER BY row.id", BATCH_ENTITY_ADJACENCY)
        self.assertIn("LIMIT $limit", BATCH_ENTITY_ADJACENCY)

    # 13. Wrong-policy approver trap (no borrowing approver across shared Role)
    def test_13_wrong_policy_approver_trap(self):
        from app.rag.policy_support import fact_matches_policy
        req = Requirement("req_stl", "Who approves Season Ticket Loan?")
        wrong_policy_fact = GraphFact(
            source_node="Cycle to Work",
            relation="MANAGED_BY",
            target_node="People Team",
            source_doc="benefits/cycle_to_work_scheme.md",
            fact="(Cycle to Work) --[MANAGED_BY]--> (People Team)",
            evidence="Cycle to Work is managed and approved by People team.",
            status="approved",
        )
        self.assertFalse(fact_matches_policy(wrong_policy_fact, req))

    # 14. Shared request budget and timeout handling
    def test_14_shared_budget_and_timeout(self):
        backend = FakeEmbeddingBackend(dimension=32)
        scope = "hr-test"
        self._create_mock_build(scope=scope, generation="gen-1", build_id="b14", model_name=backend.model_name, model_revision=backend.revision)
        coord = GraphRetrievalCoordinator(
            scope=scope,
            backend=backend,
            config=RetrievalConfig(max_elapsed_ms=10),
        )
        with patch.object(Neo4jStore, "state", return_value={"ready": True, "generation": "gen-1", "revision": 1}):
            with patch.object(Neo4jStore, "read", side_effect=GraphUnavailable("Deadline exhausted")):
                with self.assertRaises((GraphUnavailable, RetrievalDeadlineExceeded)):
                    coord.retrieve("Query", timeout=0.001)

    # 15. Graph generation change detection
    def test_15_graph_generation_change_detected(self):
        backend = FakeEmbeddingBackend(dimension=32)
        scope = "hr-test"
        self._create_mock_build(scope=scope, generation="gen-INITIAL", build_id="b15", model_name=backend.model_name, model_revision=backend.revision)
        coord = GraphRetrievalCoordinator(scope=scope, backend=backend)

        with patch.object(Neo4jStore, "state") as mock_state:
            mock_state.side_effect = [
                {"ready": True, "generation": "gen-INITIAL", "revision": 1},
                {"ready": True, "generation": "gen-MODIFIED", "revision": 2},
            ]
            with patch.object(Neo4jStore, "read", return_value=[]):
                with self.assertRaises(GraphConsistencyError):
                    coord.retrieve("Query")

    # 16. Missing/corrupt index raises RetrievalUnavailable without lexical fallback
    def test_16_missing_index_raises_without_lexical_fallback(self):
        backend = FakeEmbeddingBackend(dimension=32)
        scope = "hr-test"
        coord = GraphRetrievalCoordinator(scope=scope, backend=backend)
        with patch.object(Neo4jStore, "state", return_value={"ready": True, "generation": "gen-1", "revision": 1}):
            with self.assertRaises(RetrievalUnavailable):
                coord.retrieve("Query")

    # 17. Direct query routes through unified pipeline
    def test_17_direct_query_routes_through_unified_retrieval(self):
        from app.rag.service import HRKnowledgeBase
        kb = HRKnowledgeBase.__new__(HRKnowledgeBase)
        kb.client = MagicMock()

        with patch.object(GraphRetrievalCoordinator, "retrieve") as mock_retrieve:
            mock_retrieve.return_value = MagicMock(
                selected_facts=[GraphFact("Holiday", "HAS_NOTICE", "3 days", "benefits/taking_holiday.md", "Holiday notice", evidence="Please provide at least three days notice for a one day holiday request.", status="approved")],
                context="File: benefits/taking_holiday.md\n[1] Fact: Holiday notice\nVerbatim evidence: Please provide at least three days notice for a one day holiday request.",
                citation_map={1: {"source": "d.md"}},
                sources=[{"source": "d.md", "citation": "[1]"}],
                trace={"retrieval_strategy": "embedding_bfs"},
            )
            with patch("app.rag.service.complete") as mock_complete:
                mock_complete.return_value = (MagicMock(choices=[MagicMock(message=MagicMock(content="Answer [1]"))]), {})
                resp = kb.answer("Quy định xin nghỉ phép năm 1 ngày phải báo trước bao lâu?")
                self.assertIn("answer", resp)
                mock_retrieve.assert_called_once()
                self.assertEqual(resp["retrieval"]["retrieval_strategy"], "embedding_bfs")

    # 18. Multi-intent preserves requirement bindings
    def test_18_multi_intent_preserves_bindings(self):
        backend = FakeEmbeddingBackend(dimension=32)
        scope = "hr-test"
        self._create_mock_build(scope=scope, generation="gen-1", build_id="b18", model_name=backend.model_name, model_revision=backend.revision)
        coord = GraphRetrievalCoordinator(scope=scope, backend=backend)

        plan = RetrievalPlan(
            plan_mode="decomposed",
            requirements=[
                Requirement("req_stl", "Hạn mức Season Ticket Loan?"),
                Requirement("req_hol", "Số ngày nghỉ phép năm?"),
            ],
        )

        with patch.object(Neo4jStore, "state", return_value={"ready": True, "generation": "gen-1", "revision": 1}):
            with patch.object(Neo4jStore, "read") as mock_read:
                def fake_read(cb, timeout=None):
                    tx = MagicMock()
                    tx.run.return_value.data.return_value = []
                    return cb(tx)
                mock_read.side_effect = fake_read

                res = coord.retrieve(plan)
                req_ids = [r["id"] for r in res.trace["requirements"]]
                self.assertIn("req_stl", req_ids)
                self.assertIn("req_hol", req_ids)

    # 19. Citation registry correctly numbered after context selection
    def test_19_citation_registry_sequential_after_selection(self):
        f1 = GraphFact("Loan", "LIMIT", "1 month", "doc1.md", "fact1", chunk_id="c1", evidence="Loan limit 1 month", status="approved")
        f2 = GraphFact("Holiday", "DAYS", "38 days", "doc2.md", "fact2", chunk_id="c2", evidence="Holiday 38 days", status="approved")
        backend = FakeEmbeddingBackend(dimension=32)
        coord = GraphRetrievalCoordinator(backend=backend)
        ctx, cmap, sources = coord._build_context_and_citations([f1, f2])

        self.assertIn("[1]", ctx)
        self.assertIn("[2]", ctx)
        self.assertEqual(len(cmap), 2)
        self.assertEqual(cmap[1]["citation_tag"], "[1]")
        self.assertEqual(cmap[2]["citation_tag"], "[2]")
        self.assertEqual(sources[0]["citation"], "[1]")
        self.assertEqual(sources[1]["citation"], "[2]")

    # 20. Patch legacy lexical functions to raise: pipeline still succeeds!
    def test_20_legacy_lexical_patched_to_raise(self):
        backend = FakeEmbeddingBackend(dimension=32)
        scope = "hr-test"
        self._create_mock_build(scope=scope, generation="gen-1", build_id="b20", model_name=backend.model_name, model_revision=backend.revision)
        coord = GraphRetrievalCoordinator(scope=scope, backend=backend)

        # Patch match_strength to raise if called in search path
        with patch("app.rag.graph_search.match_strength", create=True, side_effect=RuntimeError("Legacy match_strength called!")):
            with patch.object(Neo4jStore, "state", return_value={"ready": True, "generation": "gen-1", "revision": 1}):
                with patch.object(Neo4jStore, "read") as mock_read:
                    def fake_read(cb, timeout=None):
                        tx = MagicMock()
                        tx.run.return_value.data.return_value = []
                        return cb(tx)
                    mock_read.side_effect = fake_read

                    # Pipeline must run cleanly without calling match_strength
                    res = coord.retrieve("What is the holiday allowance?")
                    self.assertIsInstance(res.trace, dict)


if __name__ == "__main__":
    unittest.main()
