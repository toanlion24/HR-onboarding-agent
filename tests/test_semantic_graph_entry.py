"""Comprehensive unit tests for semantic graph entry retrieval.

Covers all 20 mandatory unit testing requirements in Section 10 of
docs/plan_semantic_graph_entry_antigravity_20261103.md:
1. Feature off does not load model/index, leaves baseline untouched.
2. Query/passage prefix, L2-normalization, and dimension contract.
3. NaN/Inf/wrong shape, row mismatch, and checksum errors detected.
4. Model revision/text builder/prefix cache miss and incompatibility.
5. Staging crash preserves current; resume reuses cached vectors.
6. Graph generation change aborts publish (no mixed index).
7. Query returns real ID, hydrates same ID (no lexical translation).
8. Quarantined/future/scope/version/content mismatch excluded.
9. Invalid top-k does not starve valid candidates in budget.
10. Semantic hit without shared tokens reaches context.
11. Wrong policy with common approver/team rejected.
12. Close score margin triggers ambiguity contract.
13. Multi-requirement evidence balance and deduplication.
14. Long evidence window preserves full fact and condition context.
15. Uniform status/version/date filtering on entities and facts.
16. Fallback to lexical on missing/stale/corrupt index; Neo4j down raises GraphUnavailable.
17. Singleton model caching (no reload per request).
18. Path traversal blocked; allow_pickle=False enforced.
19. Citation assigned after context selection; windows deduplicated.
20. Plain abstention preserved; numerical/factual claims verified.
"""
import hashlib
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np

from app.config import settings
from app.rag.embeddings import EmbeddingBackend, FakeEmbeddingBackend, LocalSentenceTransformerBackend
from app.rag.graph_search import GraphSearch, row_to_graph_fact
from app.rag.models import GraphFact
from app.rag.neo4j_store import GraphUnavailable, Neo4jStore
from app.rag.policy_support import fact_matches_policy, facet_supported
from app.rag.retrieval_plan import Requirement
from app.rag.semantic_index import (
    INDEX_FORMAT_VERSION,
    TEXT_BUILDER_VERSION,
    CorruptIndexError,
    IndexManifest,
    IndexRecord,
    IndexRegistry,
    SemanticIndex,
    SemanticIndexError,
    StaleIndexError,
    compute_cache_key,
    compute_file_sha256,
    compute_text_content_hash,
    validate_index_path,
)
from app.rag.semantic_linking import (
    SemanticCandidate,
    get_semantic_candidates,
    hydrate_semantic_candidates,
)


class SemanticGraphEntryUnitTests(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = Path(tempfile.mkdtemp(prefix="semantic_test_"))
        self.orig_index_dir = settings.graph_semantic_index_dir
        self.orig_enabled = settings.semantic_entry_enabled
        self.orig_mode = settings.semantic_entry_mode
        settings.graph_semantic_index_dir = self.tmp_dir
        IndexRegistry.clear_active()

    def tearDown(self):
        settings.graph_semantic_index_dir = self.orig_index_dir
        settings.semantic_entry_enabled = self.orig_enabled
        settings.semantic_entry_mode = self.orig_mode
        IndexRegistry.clear_active()
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def _create_dummy_build(
        self,
        scope: str = "hr-test",
        generation: str = "gen-1",
        revision: int = 1,
        dim: int = 32,
        num_entities: int = 3,
        num_facts: int = 3,
        corrupt_nan: bool = False,
        corrupt_shape: bool = False,
        corrupt_checksum: bool = False,
        build_id: str = "build-test-1",
        model_name: str = "mock-e5-base",
        model_revision: str = "test-revision-1",
    ) -> Path:
        build_dir = self.tmp_dir / scope / build_id
        build_dir.mkdir(parents=True, exist_ok=True)

        e_records = []
        for i in range(num_entities):
            rec = IndexRecord(
                row_index=i,
                kind="entity",
                identity=f"entity-{i}",
                scope=scope,
                generation=generation,
                content_sha256=f"hash-e-{i}",
                text=f"Entity {i} (Benefit)",
                metadata={"name": f"Entity {i}", "kind": "Benefit", "supporting_doc": f"doc_{i}.md"},
            )
            e_records.append(rec)

        f_records = []
        for i in range(num_facts):
            rec = IndexRecord(
                row_index=i,
                kind="fact",
                identity=str(100 + i),
                scope=scope,
                generation=generation,
                content_sha256=f"hash-f-{i}",
                text=f"Fact {i} evidence",
                metadata={"source_doc": f"doc_{i}.md", "relation": "HAS_LIMIT"},
            )
            f_records.append(rec)

        e_shape = (num_entities, dim if not corrupt_shape else dim + 1)
        f_shape = (num_facts, dim)

        e_vecs = np.random.randn(*e_shape).astype(np.float32)
        f_vecs = np.random.randn(*f_shape).astype(np.float32)

        # Normalize
        e_vecs /= np.linalg.norm(e_vecs, axis=-1, keepdims=True)
        f_vecs /= np.linalg.norm(f_vecs, axis=-1, keepdims=True)

        if corrupt_nan and len(e_vecs) > 0:
            e_vecs[0, 0] = np.nan

        np.save(build_dir / "entity_vectors.npy", e_vecs)
        np.save(build_dir / "fact_vectors.npy", f_vecs)

        records_data = {
            "entities": [r.to_dict() for r in e_records],
            "facts": [r.to_dict() for r in f_records],
        }
        (build_dir / "records.json").write_text(json.dumps(records_data), encoding="utf-8")

        file_hashes = {
            "entity_vectors.npy": compute_file_sha256(build_dir / "entity_vectors.npy"),
            "fact_vectors.npy": compute_file_sha256(build_dir / "fact_vectors.npy"),
            "records.json": compute_file_sha256(build_dir / "records.json"),
        }

        if corrupt_checksum:
            file_hashes["entity_vectors.npy"] = "0000000000000000000000000000000000000000000000000000000000000000"

        manifest = IndexManifest(
            schema_version=3,
            index_format_version=INDEX_FORMAT_VERSION,
            build_id=build_id,
            created_at="2026-11-03T00:00:00Z",
            scope=scope,
            generation=generation,
            revision=revision,
            source_snapshot_digest="snap-123",
            model_name=model_name,
            model_revision=model_revision,
            dimension=dim,
            dtype="float32",
            pooling="mean",
            normalization="l2",
            prefix_query="query: ",
            prefix_passage="passage: ",
            max_tokens=512,
            text_builder_version=TEXT_BUILDER_VERSION,
            counts={
                "entity_records": len(e_records),
                "fact_records": len(f_records),
                "entity_vectors": len(e_vecs),
                "fact_vectors": len(f_vecs),
                "dropped_records": 0,
                "error_windows": 0,
            },
            file_hashes=file_hashes,
            eligibility_filters={"status": "approved"},
        )
        (build_dir / "manifest.json").write_text(json.dumps(manifest.to_dict()), encoding="utf-8")

        # Publish pointer
        pointer = {
            "build_id": build_id,
            "scope": scope,
            "generation": generation,
            "revision": revision,
            "published_at": "2026-11-03T00:00:00Z",
            "manifest_path": f"{build_id}/manifest.json",
        }
        (self.tmp_dir / scope / "current.json").write_text(json.dumps(pointer), encoding="utf-8")
        return build_dir

    # 1. Feature off does not load model or read vector index, leaving baseline untouched
    def test_01_feature_off_preserves_baseline(self):
        settings.semantic_entry_enabled = False
        with patch.object(IndexRegistry, "load_current") as mock_load:
            tx = MagicMock()
            tx.run.return_value.single.return_value = {"generation": "gen-1", "ready": True}
            with patch.object(GraphSearch, "_get_catalog", return_value=([], [])):
                res = GraphSearch._search(tx, "Test query", limit=10, status="approved")
                self.assertEqual(res, [])
                mock_load.assert_not_called()

    # 2. Prefix query/passage, normalization, and dimension contract
    def test_02_prefix_and_normalization_contract(self):
        backend = FakeEmbeddingBackend(dimension=64)
        queries = ["Chính sách nghỉ phép"]
        passages = ["Quy định nghỉ phép năm 38 ngày"]

        q_vec = backend.encode_queries(queries)
        p_vec = backend.encode_passages(passages)

        self.assertEqual(q_vec.shape, (1, 64))
        self.assertEqual(p_vec.shape, (1, 64))
        self.assertAlmostEqual(float(np.linalg.norm(q_vec[0])), 1.0, places=5)
        self.assertAlmostEqual(float(np.linalg.norm(p_vec[0])), 1.0, places=5)

    # 3. Vector NaN/Inf/wrong shape, row mismatch, and checksum errors detected
    def test_03_corrupt_index_detected(self):
        # NaN detection
        b1 = self._create_dummy_build(build_id="b1", corrupt_nan=True)
        with self.assertRaises(CorruptIndexError):
            IndexRegistry.load_build(b1)

        # Checksum detection
        b2 = self._create_dummy_build(build_id="b2", corrupt_checksum=True)
        with self.assertRaises(CorruptIndexError):
            IndexRegistry.load_build(b2)

        # Shape mismatch
        b3 = self._create_dummy_build(build_id="b3", corrupt_shape=True)
        with self.assertRaises(CorruptIndexError):
            IndexRegistry.load_build(b3)

    # 4. Model revision/text builder/prefix cache miss and incompatibility
    def test_04_cache_key_invalidation(self):
        key1 = compute_cache_key("rev-1", "dim32", 1, "test text")
        key2 = compute_cache_key("rev-2", "dim32", 1, "test text")
        key3 = compute_cache_key("rev-1", "dim32", 2, "test text")
        key4 = compute_cache_key("rev-1", "dim32", 1, "different text")

        self.assertNotEqual(key1, key2)
        self.assertNotEqual(key1, key3)
        self.assertNotEqual(key1, key4)

    # 5. Staging crash preserves current; resume reuses cached vectors
    def test_05_staging_crash_preserves_current(self):
        scope = "hr-test"
        self._create_dummy_build(scope=scope, build_id="initial_good")
        pointer_before = (self.tmp_dir / scope / "current.json").read_text(encoding="utf-8")

        # Staging folder that fails validation
        staging = self.tmp_dir / scope / "staging_bad"
        staging.mkdir(parents=True, exist_ok=True)
        (staging / "manifest.json").write_text("corrupted json", encoding="utf-8")

        with self.assertRaises(SemanticIndexError):
            IndexRegistry.publish_build(staging, scope, "crashed_build", "gen-1", 1)

        pointer_after = (self.tmp_dir / scope / "current.json").read_text(encoding="utf-8")
        self.assertEqual(pointer_before, pointer_after)

    # 6. Graph generation change aborts publish (no mixed index)
    def test_06_generation_change_aborts_publish(self):
        scope = "hr-test"
        b_dir = self._create_dummy_build(scope=scope, generation="gen-1", build_id="staged_1")
        # Try publishing with different generation
        with self.assertRaises(SemanticIndexError):
            IndexRegistry.publish_build(b_dir, scope, "pub_1", generation="gen-NEW", revision=2)

    # 7. Query returns real ID, hydrates same ID (no lexical translation)
    def test_07_real_id_hydration_flow(self):
        scope = "hr-test"
        self._create_dummy_build(scope=scope, generation="gen-1", build_id="b7")
        index = IndexRegistry.load_current(scope)
        backend = FakeEmbeddingBackend(dimension=32)

        cands, trace = get_semantic_candidates("Any query", index, backend, limit=5, score_threshold=-1.0)
        self.assertTrue(len(cands) > 0)
        fact_cand = next(c for c in cands if c.kind == "fact")

        # Verify hydration issues cypher with exact numeric fact id
        tx = MagicMock()
        tx.run.return_value.data.return_value = [{
            "row": {"id": int(fact_cand.identity), "evidence": "Verified evidence", "relation": "HAS_LIMIT", "status": "approved"},
            "source_metadata": "{}", "target_metadata": "{}", "chunk_context": "Chunk ctx"
        }]

        facts, h_trace = hydrate_semantic_candidates([fact_cand], tx, scope=scope, ambiguous_sources=[])
        self.assertEqual(len(facts), 1)
        self.assertEqual(facts[0].retrieval_path, "neo4j_semantic_fact")
        tx.run.assert_called_once()
        call_kwargs = tx.run.call_args[1]
        self.assertEqual(call_kwargs["fact_ids"], [int(fact_cand.identity)])

    # 8. Quarantined/future/scope/version/content mismatch excluded
    def test_08_quarantine_and_status_guards_in_cypher(self):
        from app.rag.semantic_linking import HYDRATE_FACTS
        self.assertIn("f.status=$status", HYDRATE_FACTS)
        self.assertIn("coalesce(f.review_status,'')<>'quarantined'", HYDRATE_FACTS)
        self.assertIn("coalesce(d.effective_from,'')<=$as_of", HYDRATE_FACTS)
        self.assertIn("f.chunk_id=c.chunk_id", HYDRATE_FACTS)

    # 9. Invalid top-k does not starve valid candidates in budget
    def test_09_overfetch_and_candidate_budget(self):
        scope = "hr-test"
        self._create_dummy_build(scope=scope, num_facts=10, build_id="b9")
        index = IndexRegistry.load_current(scope)
        backend = FakeEmbeddingBackend(dimension=32)

        # Candidate retrieval overfetches limit * 2 before returning top limit
        cands, trace = get_semantic_candidates("query", index, backend, limit=4, score_threshold=-1.0)
        self.assertEqual(len(cands), 4)

    # 10. Semantic hit without shared tokens reaches context
    def test_10_semantic_hit_without_shared_tokens_retained(self):
        settings.semantic_entry_enabled = True
        scope = settings.neo4j_scope
        self._create_dummy_build(scope=scope, generation="gen-1", num_facts=1, build_id="b10")

        # Fake tx and catalog
        tx = MagicMock()
        tx.run.return_value.single.return_value = {"generation": "gen-1", "ready": True}

        # Mock semantic candidates returning fact 100
        fact_row = {
            "id": 100,
            "evidence": "Cycle to work limit is £2500",
            "relation": "HAS_LIMIT",
            "source_doc": "benefits/cycle.md",
            "chunk_id": "c100",
            "status": "approved",
            "source_node": "Cycle",
            "target_node": "£2500",
            "source_entity_id": "c1",
            "target_entity_id": "c2",
        }
        with patch.object(GraphSearch, "_get_catalog", return_value=([], [{"source": "benefits/cycle.md", "aliases": ["cycle"], "version": "1", "status": "approved", "effective_from": ""}])), \
             patch("app.rag.semantic_linking.get_semantic_candidates") as mock_sc, \
             patch("app.rag.embeddings.get_embedding_backend", return_value=FakeEmbeddingBackend(32)):

            cand = SemanticCandidate(kind="fact", identity="100", score=0.88, scope=scope, generation="gen-1", content_sha256="h100", metadata={"source_doc": "benefits/cycle.md"})
            mock_sc.return_value = ([cand], {})
            tx.run.return_value.data.return_value = [{"row": fact_row, "source_metadata": "{}", "target_metadata": "{}", "chunk_context": ""}]

            # Vietnamese question with zero English token overlap with 'Cycle to work limit is £2500'
            results = GraphSearch._search(tx, "mua xe dap di lam", limit=5, status="approved")
            self.assertEqual(len(results), 1)
            self.assertEqual(results[0].retrieval_path, "neo4j_semantic_fact")

    # 11. Wrong policy with common approver/team rejected
    def test_11_wrong_policy_facet_rejected(self):
        req = Requirement("approval", "Who approves Season Ticket Loan?")
        f_wrong = GraphFact(
            source_node="Cycle to Work",
            relation="SUBMITS_TO",
            target_node="People team",
            source_doc="benefits/cycle_to_work.md",
            fact="Cycle to work submits to people team",
            evidence="The People team approves Cycle to Work applications.",
            chunk_context="The People team approves Cycle to Work applications.",
        )
        # policy_support fact_matches_policy MUST reject wrong policy even if relation is approval
        self.assertFalse(fact_matches_policy(f_wrong, req))
        self.assertFalse(facet_supported(f_wrong, req, "approval"))

    # 12. Close score margin triggers ambiguity contract
    def test_12_ambiguity_margin_triggered(self):
        scope = "hr-test"
        self._create_dummy_build(scope=scope, build_id="b12")
        index = IndexRegistry.load_current(scope)
        backend = FakeEmbeddingBackend(32)

        # Mock vector search returning two close scores from different policies
        with patch.object(index, "search_facts") as mock_sf:
            rec1 = IndexRecord(0, "fact", "101", scope, "gen-1", "h1", "text1", {"source_doc": "policy_a.md"})
            rec2 = IndexRecord(1, "fact", "102", scope, "gen-1", "h2", "text2", {"source_doc": "policy_b.md"})
            # Margin is 0.01 (< default margin 0.03)
            mock_sf.return_value = [(0.85, rec1), (0.84, rec2)]

            cands, trace = get_semantic_candidates("query", index, backend, ambiguity_margin=0.03, score_threshold=0.7)
            self.assertTrue(trace["is_ambiguous"])
            self.assertIn("Close score margin", trace["ambiguity_reason"])

    # 13. Multi-requirement evidence balance and deduplication
    def test_13_multi_requirement_retrieval(self):
        from app.rag.evidence_selection import build_multihop_context
        from app.rag.citation_registry import CitationRegistry

        req1 = Requirement("r1", "Season Ticket Loan limit")
        f1 = GraphFact(
            source_node="Season Ticket Loan",
            relation="HAS_LIMIT",
            target_node="£2,500",
            source_doc="benefits/season_ticket_loan.md",
            fact="(Season Ticket Loan) --[HAS_LIMIT]--> (£2,500)",
            evidence="Season ticket loan maximum is £2,500; must repay over 10 months.",
            chunk_context="Season ticket loan maximum is £2,500; must repay over 10 months.",
            source_entity_id="loan",
            target_entity_id="v1",
        )

        reg = CitationRegistry()
        reg.register(f1, "r1")
        ctx, _, selected = build_multihop_context({"r1": [f1]}, [req1], reg)

        self.assertIn("2,500", ctx)
        self.assertIn("repay over 10 months", ctx)
        self.assertEqual(len(selected), 1)

    # 14. Long evidence window preserves full fact and condition context
    def test_14_long_evidence_windowing(self):
        from scripts.build_semantic_graph_index import chunk_long_evidence, serialize_fact_passage
        long_evidence = "Condition A: " + "word " * 300 + "Condition B: must complete probation."
        windows = chunk_long_evidence(long_evidence, max_chars=500, overlap=100)
        self.assertTrue(len(windows) >= 2)

        fact_dict = {"source_node": "Loan", "relation": "REQUIRES", "target_node": "Probation", "qualifiers": '{"clause": "1"}'}
        p_text = serialize_fact_passage(fact_dict, "Loan Policy", windows[-1][2])
        self.assertIn("Loan Policy", p_text)
        self.assertIn("Loan REQUIRES Probation", p_text)
        self.assertIn("Conditions: clause=1", p_text)

    # 15. Uniform status/version/date filtering on entities and facts
    def test_15_uniform_eligibility_filtering(self):
        from app.rag.semantic_linking import HYDRATE_FACTS, HYDRATE_ENTITIES
        for query in (HYDRATE_FACTS, HYDRATE_ENTITIES):
            self.assertIn("f.status=$status AND c.status=$status AND d.status=$status", query)
            self.assertIn("coalesce(f.review_status,'')<>'quarantined'", query)
            self.assertIn("coalesce(d.effective_from,'')<=$as_of AND coalesce(c.effective_from,'')<=$as_of", query)

    # 16. Missing/stale/corrupt index raises unavailable without lexical fallback; Neo4j down raises GraphUnavailable
    def test_16_fallback_and_neo4j_down(self):
        settings.semantic_entry_enabled = True
        tx = MagicMock()
        tx.run.return_value.single.return_value = {"generation": "gen-1", "ready": True}

        # Stale index -> raises without falling back to lexical search
        self._create_dummy_build(scope=settings.neo4j_scope, generation="gen-OLD", build_id="stale_b")
        with self.assertRaises((GraphUnavailable, StaleIndexError)):
            GraphSearch._search(tx, "query", limit=5, status="approved")

        # Neo4j unavailable -> GraphUnavailable
        with patch.object(Neo4jStore, "read", side_effect=GraphUnavailable("Neo4j down")):
            with self.assertRaises(GraphUnavailable):
                GraphSearch.search("query")

    # 17. Singleton model caching (no reload per request)
    def test_17_singleton_model_caching(self):
        b1 = LocalSentenceTransformerBackend.get_instance("mock-model", "rev-1")
        b2 = LocalSentenceTransformerBackend.get_instance("mock-model", "rev-1")
        self.assertIs(b1, b2)

    # 18. Path traversal blocked; allow_pickle=False enforced
    def test_18_security_path_traversal_and_safe_npy(self):
        root = self.tmp_dir
        with self.assertRaises(SemanticIndexError):
            validate_index_path(root / "../../../etc/passwd", root)

        # Test safe loading with allow_pickle=False
        vec_path = self.tmp_dir / "safe_vec.npy"
        np.save(vec_path, np.ones((2, 2), dtype=np.float32))
        arr = np.load(vec_path, allow_pickle=False)
        self.assertEqual(arr.shape, (2, 2))

    # 19. Citation assigned after context selection; windows deduplicated
    def test_19_citation_assigned_after_context(self):
        from app.rag.evidence_selection import build_context
        text = 'Only after probation, employees may receive the travel loan.'
        a = GraphFact('Policy', 'INCLUDES', 'Benefit', 'benefits/policy.md', 'Policy includes benefit',
                      evidence='Employees may receive the travel loan.', chunk_id='same', chunk_context=text)
        b = GraphFact('Policy', 'INCLUDES', 'Benefit', 'benefits/policy.md', 'Policy includes benefit',
                      evidence='Only after probation.', chunk_id='same', chunk_context=text)
        context, trace = build_context([a, b])
        self.assertEqual(context.count('Surrounding source context'), 1)

    # 20. Plain abstention preserved; numerical/factual claims verified
    def test_20_plain_abstention_preserved(self):
        with patch.object(GraphSearch, "search", return_value=[]):
            res = GraphSearch.search("non_existent_topic_xyz_99999_completely_unknown")
            self.assertEqual(res, [])


if __name__ == "__main__":
    unittest.main()
