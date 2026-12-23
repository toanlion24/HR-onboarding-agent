"""Reproducible retrieval benchmark for HR knowledge graph; no LLM calls."""
import argparse
import hashlib
import json
import math
import os
import re
import statistics
import subprocess
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from app.config import settings
from app.rag.graph_search import GraphSearch
from app.rag.neo4j_store import Neo4jStore
from scripts.evaluation_common import normalized_text, supports

ROOT = Path(__file__).resolve().parents[1]
DOCS_DIR = ROOT / "data/documents"

CODE_FILES = [
    "app/rag/graph_search.py",
    "app/rag/neo4j_store.py",
    "app/rag/ontology.py",
    "app/rag/graph_schema.py",
    "app/rag/evidence.py",
    "app/rag/topics.py",
    "scripts/evaluation_common.py",
]

FIXTURES = {
    "regression": ROOT / "tests/fixtures/graph_retrieval_gold.json",
    "holdout": ROOT / "tests/fixtures/graph_retrieval_holdout.json",
    "tuned_new_holdout": ROOT / "tests/fixtures/graph_optimization_holdout.json",
    "extended": ROOT / "tests/fixtures/extended_benchmark.json",
}

SCORE_GATE_THRESHOLDS = [6.0, 7.0, 8.0, 8.5, 9.0, 10.0, 12.0]


def get_git_commit():
    try:
        r = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True)
        return r.stdout.strip()
    except Exception:
        return None


def hash_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_benchmark(scope=None, output_path=None, run_cold=True):
    if scope:
        settings.neo4j_scope = scope
    GraphSearch.clear()

    start_fp = Neo4jStore.fingerprint()
    state = Neo4jStore.state()
    commit_sha = get_git_commit()

    code_hashes = {f: hash_file(ROOT / f) for f in CODE_FILES if (ROOT / f).exists()}
    fixture_hashes = {name: hash_file(path) for name, path in FIXTURES.items()}

    config_params = {
        "neo4j_scope": settings.neo4j_scope,
        "neo4j_database": settings.neo4j_database,
        "neo4j_uri": settings.neo4j_uri,
        "as_of_date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
    }
    config_hash = hashlib.sha256(json.dumps(config_params, sort_keys=True).encode()).hexdigest()

    metadata = {
        "benchmark_timestamp": datetime.now(timezone.utc).isoformat(),
        "git_commit": commit_sha,
        "code_hashes": code_hashes,
        "fixture_hashes": fixture_hashes,
        "config_params": config_params,
        "config_hash": config_hash,
        "graph_fingerprint": start_fp,
        "graph_generation": state["generation"],
        "graph_revision": state["revision"],
        "scope": settings.neo4j_scope,
    }

    report = {
        "metadata": metadata,
        "definitions": {
            "document_hit_at_k": "At least one hit in top-k has source_doc == target_doc. Denominator: count of supported questions.",
            "evidence_hit_at_k": "At least one hit in top-k satisfies supports(case, fact). Denominator: count of supported questions.",
            "mechanical_quote_in_context": "Mechanical string match of gold source_quote inside retrieved fact evidence or chunk_context. NOT a guarantee of semantic completeness.",
            "non_gold_document_hit": "Fact whose source_doc is not target_doc. May still be relevant HR context; not automatically harmful noise.",
            "score_gate_survey": "Evaluation of candidate retrieval score thresholds: percentage of unsupported queries suppressed vs supported queries mistakenly suppressed (false refusals)."
        },
        "datasets": {},
        "overall_latency": {},
        "score_gate_survey": {},
        "graph_unchanged": True,
    }

    all_cold_latencies = []
    all_warm_latencies = []
    all_supported_max_scores = []
    all_unsupported_max_scores = []

    for ds_name, fixture_path in FIXTURES.items():
        cases = json.loads(fixture_path.read_text(encoding="utf-8"))
        dataset_cases = []
        cold_latencies = []
        warm_latencies = []

        for case in cases:
            q = case["question"]

            # Cold latency measurement (clear catalog cache)
            cold_ms = None
            if run_cold:
                GraphSearch.clear()
                t0 = time.perf_counter()
                GraphSearch.search(q, limit=15)
                cold_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                cold_latencies.append(cold_ms)
                all_cold_latencies.append(cold_ms)

            # Warm run measurement
            t1 = time.perf_counter()
            hits = GraphSearch.search(q, limit=15)
            warm_ms = round((time.perf_counter() - t1) * 1000.0, 2)
            warm_latencies.append(warm_ms)
            all_warm_latencies.append(warm_ms)

            hit_dicts = [asdict(f) for f in hits]
            max_score = max([f.score for f in hits], default=0.0)

            case_entry = {
                "id": case["id"],
                "kind": case.get("kind", "supported"),
                "topic": case.get("topic", ""),
                "language": case.get("language", "en"),
                "question": q,
                "cold_latency_ms": cold_ms,
                "warm_latency_ms": warm_ms,
                "hit_count": len(hits),
                "max_score": round(max_score, 2),
                "hits": [
                    {
                        "rank": i,
                        "score": round(f.score, 2),
                        "fact_id": f.qualifiers.get("fact_id", "") or f.source_doc + f":{i}",
                        "source_doc": f.source_doc,
                        "fact_triple": f.fact,
                        "evidence": f.evidence,
                        "chunk_id": f.chunk_id,
                        "chunk_context": f.chunk_context
                    }
                    for i, f in enumerate(hits, 1)
                ]
            }

            if case.get("kind") == "supported":
                target_doc = case["document"]
                case_entry["target_doc"] = target_doc
                case_entry["evidence_terms"] = case.get("evidence_terms", [])
                all_supported_max_scores.append(max_score)

                doc_ranks = [i for i, h in enumerate(hits, 1) if h.source_doc == target_doc]
                case_entry["doc_rank"] = doc_ranks[0] if doc_ranks else None

                ev_ranks = [i for i, h in enumerate(hit_dicts, 1) if supports(case, h)]
                case_entry["evidence_rank"] = ev_ranks[0] if ev_ranks else None

                sq = case.get("source_quote", "")
                norm_sq = normalized_text(sq) if sq else ""
                in_ev = any(norm_sq and norm_sq in normalized_text(h.evidence) for h in hits) if norm_sq else False
                in_ctx = any(norm_sq and norm_sq in normalized_text(h.chunk_context) for h in hits) if norm_sq else False
                terms_in_ctx = any(
                    all(normalized_text(t) in normalized_text(h.chunk_context) for t in case.get("evidence_terms", []))
                    for h in hits if h.source_doc == target_doc
                )

                case_entry["mechanical_quote_in_evidence"] = in_ev
                case_entry["mechanical_quote_in_context"] = in_ctx
                case_entry["mechanical_terms_in_context"] = terms_in_ctx
                case_entry["context_rescue"] = (not ev_ranks) and terms_in_ctx

                non_gold_top5 = [h.source_doc for h in hits[:5] if h.source_doc != target_doc]
                non_gold_top15 = [h.source_doc for h in hits[:15] if h.source_doc != target_doc]
                case_entry["non_gold_doc_count_top5"] = len(non_gold_top5)
                case_entry["non_gold_doc_count_top15"] = len(non_gold_top15)
                case_entry["non_gold_docs_top5"] = non_gold_top5
            else:
                all_unsupported_max_scores.append(max_score)

            dataset_cases.append(case_entry)

        supp_cases = [c for c in dataset_cases if c["kind"] == "supported"]
        unsupp_cases = [c for c in dataset_cases if c["kind"] == "unsupported"]
        n_supp = len(supp_cases)

        doc_hit1 = sum(1 for c in supp_cases if c["doc_rank"] == 1)
        doc_hit5 = sum(1 for c in supp_cases if c["doc_rank"] is not None and c["doc_rank"] <= 5)
        doc_hit15 = sum(1 for c in supp_cases if c["doc_rank"] is not None)
        doc_mrr = sum(1.0 / c["doc_rank"] for c in supp_cases if c["doc_rank"]) / n_supp if n_supp else 0.0

        ev_hit1 = sum(1 for c in supp_cases if c["evidence_rank"] == 1)
        ev_hit5 = sum(1 for c in supp_cases if c["evidence_rank"] is not None and c["evidence_rank"] <= 5)
        ev_hit15 = sum(1 for c in supp_cases if c["evidence_rank"] is not None)
        ev_mrr = sum(1.0 / c["evidence_rank"] for c in supp_cases if c["evidence_rank"]) / n_supp if n_supp else 0.0

        warm_latencies.sort()
        p50 = warm_latencies[len(warm_latencies) // 2] if warm_latencies else 0.0
        p95 = warm_latencies[math.ceil(len(warm_latencies) * 0.95) - 1] if warm_latencies else 0.0

        cold_p50 = None
        cold_p95 = None
        if cold_latencies:
            cold_latencies.sort()
            cold_p50 = cold_latencies[len(cold_latencies) // 2]
            cold_p95 = cold_latencies[math.ceil(len(cold_latencies) * 0.95) - 1]

        report["datasets"][ds_name] = {
            "metrics": {
                "total_cases": len(cases),
                "supported_count": n_supp,
                "unsupported_count": len(unsupp_cases),
                "doc_retrieval": {
                    "hit_at_1": doc_hit1,
                    "hit_at_5": doc_hit5,
                    "hit_at_15": doc_hit15,
                    "hit_at_15_pct": round(doc_hit15 / n_supp * 100, 2) if n_supp else 0.0,
                    "mrr": round(doc_mrr, 4)
                },
                "evidence_retrieval": {
                    "hit_at_1": ev_hit1,
                    "hit_at_5": ev_hit5,
                    "hit_at_15": ev_hit15,
                    "hit_at_15_pct": round(ev_hit15 / n_supp * 100, 2) if n_supp else 0.0,
                    "mrr": round(ev_mrr, 4)
                },
                "context_indicators": {
                    "quote_in_evidence": sum(1 for c in supp_cases if c.get("mechanical_quote_in_evidence")),
                    "quote_in_context": sum(1 for c in supp_cases if c.get("mechanical_quote_in_context")),
                    "context_rescues": [c["id"] for c in supp_cases if c.get("context_rescue")],
                    "context_rescues_count": sum(1 for c in supp_cases if c.get("context_rescue")),
                },
                "non_gold_content": {
                    "avg_non_gold_top5": round(sum(c.get("non_gold_doc_count_top5", 0) for c in supp_cases) / n_supp, 2) if n_supp else 0.0,
                    "avg_non_gold_top15": round(sum(c.get("non_gold_doc_count_top15", 0) for c in supp_cases) / n_supp, 2) if n_supp else 0.0,
                },
                "latency_warm_ms": {
                    "min": round(warm_latencies[0], 2) if warm_latencies else 0.0,
                    "p50": round(p50, 2),
                    "p95": round(p95, 2),
                    "max": round(warm_latencies[-1], 2) if warm_latencies else 0.0,
                    "mean": round(statistics.mean(warm_latencies), 2) if warm_latencies else 0.0,
                },
                "latency_cold_ms": {
                    "p50": round(cold_p50, 2) if cold_p50 else None,
                    "p95": round(cold_p95, 2) if cold_p95 else None,
                }
            },
            "cases": dataset_cases
        }

    # Overall latency
    all_warm_latencies.sort()
    report["overall_latency"]["warm_ms"] = {
        "p50": round(all_warm_latencies[len(all_warm_latencies) // 2], 2),
        "p95": round(all_warm_latencies[math.ceil(len(all_warm_latencies) * 0.95) - 1], 2),
        "mean": round(statistics.mean(all_warm_latencies), 2)
    }
    if all_cold_latencies:
        all_cold_latencies.sort()
        report["overall_latency"]["cold_ms"] = {
            "p50": round(all_cold_latencies[len(all_cold_latencies) // 2], 2),
            "p95": round(all_cold_latencies[math.ceil(len(all_cold_latencies) * 0.95) - 1], 2),
            "mean": round(statistics.mean(all_cold_latencies), 2)
        }

    # Score Gate Survey across multiple thresholds
    gate_survey = {}
    tot_unsupp = len(all_unsupported_max_scores)
    tot_supp = len(all_supported_max_scores)
    for thresh in SCORE_GATE_THRESHOLDS:
        unsupp_blocked = sum(1 for s in all_unsupported_max_scores if s < thresh)
        unsupp_leaked = sum(1 for s in all_unsupported_max_scores if s >= thresh)
        supp_blocked = sum(1 for s in all_supported_max_scores if s < thresh)
        supp_passed = sum(1 for s in all_supported_max_scores if s >= thresh)
        gate_survey[str(thresh)] = {
            "threshold": thresh,
            "unsupported_blocked": unsupp_blocked,
            "unsupported_blocked_pct": round(unsupp_blocked / tot_unsupp * 100, 2) if tot_unsupp else 0.0,
            "unsupported_leaked": unsupp_leaked,
            "supported_falsely_blocked": supp_blocked,
            "supported_false_refusal_pct": round(supp_blocked / tot_supp * 100, 2) if tot_supp else 0.0,
            "supported_passed": supp_passed
        }
    report["score_gate_survey"] = {
        "total_supported": tot_supp,
        "total_unsupported": tot_unsupp,
        "thresholds": gate_survey,
        "note": "A score gate is a retrieval filter, not a final refusal decision. High thresholds block out-of-domain queries but cause severe false refusals on valid questions."
    }

    end_fp = Neo4jStore.fingerprint()
    report["graph_unchanged"] = (start_fp == end_fp)

    if output_path:
        out_p = Path(output_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Benchmark results written to {out_p}")

    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", default=None, help="Neo4j scope to benchmark")
    parser.add_argument("--output", type=Path, default=None, help="Output JSON path")
    parser.add_argument("--no-cold", action="store_true", help="Skip cold cache measurement")
    args = parser.parse_args()

    try:
        report = run_benchmark(scope=args.scope, output_path=args.output, run_cold=not args.no_cold)
        print(json.dumps({
            "scope": report["metadata"]["scope"],
            "graph_fingerprint": report["metadata"]["graph_fingerprint"],
            "warm_p50_ms": report["overall_latency"]["warm_ms"]["p50"],
            "warm_p95_ms": report["overall_latency"]["warm_ms"]["p95"],
            "datasets": {k: v["metrics"]["evidence_retrieval"] for k, v in report["datasets"].items()}
        }, indent=2))
    finally:
        Neo4jStore.close()


if __name__ == "__main__":
    main()
