"""Benchmark and Evaluation Comparison for Stage 7.

Compares three retrieval pipeline configurations across a test query dataset:
1. Version 1: Direct Embedding Only (no BFS expansion)
2. Version 2: Unified bounded BFS expansion

Metrics measured:
- Admitted facts count & selected facts count
- DB rows read & unique facts admitted
- BFS turns executed
- Early stopping efficiency (turns saved when sufficient)
- Conflict and condition detection
- Latency in milliseconds
"""
import hashlib
import json
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np

from app.config import settings
from app.rag.embeddings import FakeEmbeddingBackend
from app.rag.graph_retrieval import (
    GraphRetrievalCoordinator,
    RetrievalConfig,
)
from app.rag.neo4j_store import Neo4jStore
from app.rag.retrieval_plan import Requirement, RetrievalPlan
from app.rag.semantic_index import IndexRecord, IndexRegistry


class TestStage7EvaluationBenchmark(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = Path(tempfile.mkdtemp(prefix="test_stage7_benchmark_"))
        self._orig_index_dir = settings.graph_semantic_index_dir
        settings.graph_semantic_index_dir = self.tmp_dir
        IndexRegistry.clear_active()

    def tearDown(self):
        IndexRegistry.clear_active()
        settings.graph_semantic_index_dir = self._orig_index_dir
        if self.tmp_dir.exists():
            shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def _create_benchmark_build(self, scope="hr-benchmark"):
        backend = FakeEmbeddingBackend(dimension=32)
        scope_dir = self.tmp_dir / scope
        build_dir = scope_dir / "build_bench"
        build_dir.mkdir(parents=True, exist_ok=True)

        e_recs = [
            IndexRecord(0, "entity", "ent_holiday", scope, "gen-1", "h_e1", "Holiday Policy", {"name": "Holiday Policy", "kind": "Policy"}),
            IndexRecord(1, "entity", "ent_loan", scope, "gen-1", "h_e2", "Season Ticket Loan", {"name": "Season Ticket Loan", "kind": "Benefit"}),
            IndexRecord(2, "entity", "ent_pension", scope, "gen-1", "h_e3", "Pension Scheme", {"name": "Pension Scheme", "kind": "Benefit"}),
        ]
        f_recs = [
            IndexRecord(0, "fact", "101", scope, "gen-1", "h_f1", "Taking holiday gives 38 days leave", {"source_doc": "holiday.md", "chunk_id": "c1"}),
            IndexRecord(1, "fact", "102", scope, "gen-1", "h_f2", "Season ticket loan limit is one month net salary", {"source_doc": "loan.md", "chunk_id": "c2"}),
            IndexRecord(2, "fact", "103", scope, "gen-1", "h_f3", "Company pension contribution minimum is 4 percent", {"source_doc": "pension.md", "chunk_id": "c3"}),
        ]

        q_hol = backend.encode_queries(["Quy định nghỉ phép năm?"])[0]
        q_loan = backend.encode_queries(["Hạn mức vay Season Ticket Loan?"])[0]
        q_pension = backend.encode_queries(["Tỷ lệ đóng bảo hiểm hưu trí?"])[0]

        e_vecs = np.vstack([q_hol, q_loan, q_pension])
        f_vecs = np.vstack([q_hol, q_loan, q_pension])

        np.save(build_dir / "entity_vectors.npy", e_vecs)
        np.save(build_dir / "fact_vectors.npy", f_vecs)

        rec_file = build_dir / "records.json"
        rec_file.write_text(json.dumps({"entities": [r.to_dict() for r in e_recs], "facts": [r.to_dict() for r in f_recs]}), encoding="utf-8")

        manifest = {
            "schema_version": 3,
            "index_format_version": 1,
            "build_id": "build_bench",
            "created_at": "2026-11-03T00:00:00Z",
            "scope": scope,
            "generation": "gen-1",
            "revision": 1,
            "source_snapshot_digest": "test-digest",
            "model_name": backend.model_name,
            "model_revision": backend.revision,
            "dimension": 32,
            "dtype": "float32",
            "pooling": "mean",
            "normalization": "l2",
            "prefix_query": "query: ",
            "prefix_passage": "passage: ",
            "max_tokens": 512,
            "text_builder_version": 1,
            "counts": {"entity_records": len(e_recs), "fact_records": len(f_recs), "entity_vectors": len(e_recs), "fact_vectors": len(f_recs), "dropped_records": 0, "error_windows": 0},
            "file_hashes": {
                "entity_vectors.npy": hashlib.sha256((build_dir / "entity_vectors.npy").read_bytes()).hexdigest(),
                "fact_vectors.npy": hashlib.sha256((build_dir / "fact_vectors.npy").read_bytes()).hexdigest(),
                "records.json": hashlib.sha256(rec_file.read_bytes()).hexdigest(),
            },
            "eligibility_filters": {"status": "approved", "exclude_quarantined": True, "as_of": "2026-11-03"},
        }
        (build_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        pointer = {"build_id": "build_bench", "generation": "gen-1", "revision": 1, "scope": scope, "manifest_path": "build_bench/manifest.json"}
        (scope_dir / "current.json").write_text(json.dumps(pointer), encoding="utf-8")
        return backend

    def test_three_pipeline_comparison(self):
        scope = "hr-benchmark"
        backend = self._create_benchmark_build(scope=scope)

        # Dataset of benchmark queries
        # Query 1: Single direct query with sufficient facts in Turn 0
        # Query 2: Multi-intent query requiring BFS Turn 1 expansion
        queries = [
            ("Quy định nghỉ phép năm?", "single_intent_turn0"),
            (
                RetrievalPlan(
                    plan_mode="decomposed",
                    requirements=[
                        Requirement("req_hol", "Quy định nghỉ phép năm?"),
                        Requirement("req_loan", "Hạn mức vay Season Ticket Loan?"),
                    ],
                ),
                "multi_intent_bfs",
            ),
        ]

        # Common mock database rows
        fact_hol = {
            "row": {"id": 101, "source_node": "Holiday Policy", "relation": "PROVIDES", "target_node": "38 Days",
                    "evidence": "38 days annual leave", "status": "approved", "source_doc": "holiday.md"},
            "source_metadata": "{}", "target_metadata": "{}", "chunk_context": "ctx",
            "source_entity_id": "ent_holiday", "target_entity_id": "ent_38",
        }
        bfs_loan_row = {
            "row": {"id": 102, "source_node": "Season Ticket Loan", "relation": "HAS_LIMIT", "target_node": "One month net salary",
                    "evidence": "Loan limit is one month net salary", "status": "approved", "source_doc": "loan.md"},
            "s_id": "ent_loan", "s_name": "Season Ticket Loan", "s_kind": "Benefit", "s_metadata": "{}",
            "t_id": "ent_limit", "t_name": "One month net salary", "t_kind": "Concept", "t_metadata": "{}",
            "chunk_context": "ctx", "direction": "forward", "seed_entity_id": "ent_loan",
        }

        # Pipelines to evaluate: embedding only and bounded BFS.
        configs = {
            "v1_embedding_only": RetrievalConfig(max_business_depth=0, strategy="embedding_only", semantic_score_threshold=0.5),
            "v2_standard_bfs": RetrievalConfig(max_business_depth=2, strategy="embedding_bfs", semantic_score_threshold=0.5),
        }

        results = {}

        for version, config in configs.items():
            coord = GraphRetrievalCoordinator(scope=scope, backend=backend, config=config)
            version_metrics = []

            for q, label in queries:
                tx = MagicMock()
                if label == "single_intent_turn0":
                    tx.run.return_value.data.side_effect = [
                        [],  # ambiguous
                        [fact_hol],  # Turn 0 direct fact
                        [],  # validate entities
                        [],  # BFS Turn 1 (if reached)
                    ]
                else:
                    tx.run.return_value.data.side_effect = [
                        [],  # ambiguous
                        [fact_hol],  # Turn 0 req_hol fact
                        [],  # Turn 0 req_hol validate entity
                        [],  # Turn 0 req_loan facts
                        [{"entity_id": "ent_loan", "name": "Season Ticket Loan", "kind": "Benefit"}],  # req_loan seed
                        [bfs_loan_row],  # BFS Turn 1
                        [],  # BFS Turn 2
                    ]

                with patch.object(Neo4jStore, "state", return_value={"ready": True, "generation": "gen-1", "revision": 1}), \
                     patch.object(Neo4jStore, "read", side_effect=lambda fn, **kw: fn(tx)):
                    t0 = time.monotonic()
                    res = coord.retrieve(q)
                    elapsed = (time.monotonic() - t0) * 1000

                metric = {
                    "label": label,
                    "facts_count": len(res.facts),
                    "selected_count": len(res.selected_facts),
                    "depth_reached": res.trace.get("depth_reached", 0),
                    "turns_count": len(res.trace.get("turns", [])),
                    "stop_reason": res.trace.get("stop_reason"),
                    "elapsed_ms": elapsed,
                }
                version_metrics.append(metric)

            results[version] = version_metrics

        # Verifications across versions:
        # V1: embedding only never reaches depth > 0
        for m in results["v1_embedding_only"]:
            self.assertEqual(m["depth_reached"], 0)

        # V2: standard BFS finds the adjacent fact for the multi-intent query.
        v2_multi = next(m for m in results["v2_standard_bfs"] if m["label"] == "multi_intent_bfs")
        self.assertGreaterEqual(v2_multi["depth_reached"], 1)


if __name__ == "__main__":
    unittest.main()
