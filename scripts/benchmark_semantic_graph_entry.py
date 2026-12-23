"""Comprehensive benchmark script comparing Strategy A, Strategy B, and Strategy C.

Adheres strictly to docs/plan_semantic_graph_entry_antigravity_20261103.md section 11.
No production graph modification, no test cheating, no hardcoded answer shortcuts.
"""
import json
import logging
import os
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import settings
# Use host container port for local execution if not already set
if "neo4j:" in settings.neo4j_uri or "127.0.0.1" in settings.neo4j_uri:
    settings.neo4j_uri = "bolt://127.0.0.1:7688"

from app.rag.citation_registry import CitationRegistry
from app.rag.embeddings import get_embedding_backend
from app.rag.evidence_selection import build_context, build_multihop_context
from app.rag.graph_search import GraphSearch
from app.rag.neo4j_store import Neo4jStore, GraphUnavailable
from app.rag.retrieval_plan import Requirement

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("benchmark_semantic_graph_entry")

ARTIFACTS_DIR = ROOT / "data" / "artifacts_semantic_graph_entry_20261103"
ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
BENCHMARK_FILE = ROOT / "data" / "semantic_benchmark" / "cases_frozen.json"


def get_process_memory_mb() -> float:
    try:
        import psutil
        process = psutil.Process(os.getpid())
        return round(process.memory_info().rss / (1024 * 1024), 2)
    except Exception:
        return 0.0


def check_evidence_coverage(facts: list, expected_groups: list[str]) -> tuple[float, list[str]]:
    if not expected_groups:
        return 1.0, []
    combined_evidence = " ".join(
        (f.evidence or "") + " " + (f.chunk_context or "") for f in facts
    ).casefold()

    found = []
    for exp in expected_groups:
        # Check phrase or all words in expectation
        exp_clean = exp.casefold().strip()
        words = [w for w in exp_clean.split() if len(w) > 2]
        if exp_clean in combined_evidence or (words and all(w in combined_evidence for w in words)):
            found.append(exp)

    recall = len(found) / len(expected_groups) if expected_groups else 1.0
    return round(recall, 4), found


def run_benchmark():
    if not BENCHMARK_FILE.exists():
        raise FileNotFoundError(f"Benchmark file not found: {BENCHMARK_FILE}")

    with open(BENCHMARK_FILE, "r", encoding="utf-8") as f:
        cases = json.load(f)

    logger.info("Loaded %d benchmark cases from %s", len(cases), BENCHMARK_FILE)

    # Warm up embedding backend and Neo4j catalog
    logger.info("Warming up embedding model and Neo4j catalog...")
    settings.semantic_entry_enabled = True
    backend = get_embedding_backend()
    backend._ensure_loaded()
    GraphSearch.clear()
    # Warmup search
    _ = GraphSearch.search("test warm query", limit=2, semantic_mode="entity_and_fact")

    mem_start = get_process_memory_mb()
    logger.info("Starting memory: %.2f MB", mem_start)

    strategies = ["A", "B", "C"]
    strategy_modes = {
        "A": "off",
        "B": "entity_only",
        "C": "entity_and_fact",
    }

    # Tracking per strategy
    results_by_strategy = {s: [] for s in strategies}
    context_results = {s: [] for s in strategies}
    latencies = {s: [] for s in strategies}
    trace_records = []

    for idx, case in enumerate(cases, 1):
        case_id = case["id"]
        category = case["category"]
        split = case["split"]
        question = case["question"]
        ref_docs = set(case.get("reference_docs") or [])
        expected_ev = case.get("expected_evidence_groups") or []
        is_ood = (category == "out_of_domain")

        logger.info("[%d/%d] Case %s (%s, %s): %s", idx, len(cases), case_id, category, split, question[:60])

        for strat in strategies:
            mode = strategy_modes[strat]
            t0 = time.monotonic()
            try:
                retrieved = GraphSearch.search(
                    query=question,
                    limit=10,
                    status="approved",
                    semantic_mode=mode,
                )
            except Exception as err:
                logger.error("Search error in case %s, strat %s: %s", case_id, strat, err)
                retrieved = []
            elapsed_ms = round((time.monotonic() - t0) * 1000, 2)
            latencies[strat].append(elapsed_ms)

            # Evaluate entry metrics
            top_1_doc = retrieved[0].source_doc if len(retrieved) > 0 else ""
            top_3_docs = {f.source_doc for f in retrieved[:3]}
            top_5_docs = {f.source_doc for f in retrieved[:5]}
            all_docs = {f.source_doc for f in retrieved}

            hit_1 = bool(top_1_doc in ref_docs) if ref_docs else False
            hit_3 = bool(top_3_docs & ref_docs) if ref_docs else False
            hit_5 = bool(top_5_docs & ref_docs) if ref_docs else False
            doc_recall = len(all_docs & ref_docs) / len(ref_docs) if ref_docs else (0.0 if not is_ood else 1.0)

            # Precision
            if retrieved:
                matching_facts = sum(1 for f in retrieved if f.source_doc in ref_docs)
                precision = round(matching_facts / len(retrieved), 4)
            else:
                precision = 1.0 if is_ood else 0.0

            # Evidence coverage
            ev_recall, found_ev = check_evidence_coverage(retrieved, expected_ev)

            # False acceptance on OOD
            if is_ood:
                # OOD should return 0 facts or abstain
                false_acceptance = (len(retrieved) > 0)
            else:
                false_acceptance = False

            # Retrieval paths breakdown
            paths = [getattr(f, "retrieval_path", "unknown") for f in retrieved]

            case_eval = {
                "case_id": case_id,
                "category": category,
                "split": split,
                "hit_1": hit_1,
                "hit_3": hit_3,
                "hit_5": hit_5,
                "doc_recall": round(doc_recall, 4),
                "evidence_recall": ev_recall,
                "precision": precision,
                "false_acceptance": false_acceptance,
                "retrieved_count": len(retrieved),
                "latency_ms": elapsed_ms,
                "paths": paths,
            }
            results_by_strategy[strat].append(case_eval)

            # Assembled context evaluation
            reg = CitationRegistry()
            req = Requirement("r1", question)
            for f in retrieved:
                reg.register(f, "r1")

            ctx, _, selected = build_multihop_context({"r1": retrieved}, [req], reg)
            ctx_ev_recall, ctx_found = check_evidence_coverage(selected, expected_ev)

            ctx_eval = {
                "case_id": case_id,
                "category": category,
                "split": split,
                "selected_facts_count": len(selected),
                "context_length": len(ctx),
                "context_evidence_recall": ctx_ev_recall,
                "has_abstention": ("Chưa xác định được đoạn nguồn" in ctx) or (len(ctx.strip()) == 0),
            }
            context_results[strat].append(ctx_eval)

            # Trace log
            trace_records.append({
                "case_id": case_id,
                "strategy": strat,
                "mode": mode,
                "question": question,
                "retrieved_facts": [
                    {
                        "id": getattr(f, "id", None),
                        "source_doc": f.source_doc,
                        "fact": f.fact,
                        "path": getattr(f, "retrieval_path", ""),
                        "score": round(getattr(f, "score", 0.0), 4),
                    }
                    for f in retrieved[:5]
                ],
                "selected_facts_count": len(selected),
                "latency_ms": elapsed_ms,
            })

    mem_end = get_process_memory_mb()
    logger.info("Ending memory: %.2f MB (delta: +%.2f MB)", mem_end, mem_end - mem_start)

    # Compute Summary Metrics per Strategy
    def aggregate_metrics(strat_results: list[dict], strat_contexts: list[dict]) -> dict:
        total = len(strat_results)
        non_ood = [r for r in strat_results if r["category"] != "out_of_domain"]
        ood = [r for r in strat_results if r["category"] == "out_of_domain"]

        return {
            "total_cases": total,
            "non_ood_count": len(non_ood),
            "ood_count": len(ood),
            "overall": {
                "hit_at_1": round(sum(1 for r in non_ood if r["hit_1"]) / len(non_ood), 4) if non_ood else 0.0,
                "hit_at_3": round(sum(1 for r in non_ood if r["hit_3"]) / len(non_ood), 4) if non_ood else 0.0,
                "hit_at_5": round(sum(1 for r in non_ood if r["hit_5"]) / len(non_ood), 4) if non_ood else 0.0,
                "doc_recall": round(sum(r["doc_recall"] for r in non_ood) / len(non_ood), 4) if non_ood else 0.0,
                "evidence_recall": round(sum(r["evidence_recall"] for r in non_ood) / len(non_ood), 4) if non_ood else 0.0,
                "precision": round(sum(r["precision"] for r in non_ood) / len(non_ood), 4) if non_ood else 0.0,
                "false_acceptance_rate": round(sum(1 for r in ood if r["false_acceptance"]) / len(ood), 4) if ood else 0.0,
            },
            "by_split": {
                "development": {
                    "evidence_recall": round(sum(r["evidence_recall"] for r in non_ood if r["split"] == "development") / sum(1 for r in non_ood if r["split"] == "development"), 4),
                    "hit_at_3": round(sum(1 for r in non_ood if r["split"] == "development" and r["hit_3"]) / sum(1 for r in non_ood if r["split"] == "development"), 4),
                },
                "holdout": {
                    "evidence_recall": round(sum(r["evidence_recall"] for r in non_ood if r["split"] == "holdout") / sum(1 for r in non_ood if r["split"] == "holdout"), 4),
                    "hit_at_3": round(sum(1 for r in non_ood if r["split"] == "holdout" and r["hit_3"]) / sum(1 for r in non_ood if r["split"] == "holdout"), 4),
                },
            },
            "by_category": {
                cat: {
                    "count": sum(1 for r in strat_results if r["category"] == cat),
                    "evidence_recall": round(sum(r["evidence_recall"] for r in strat_results if r["category"] == cat) / sum(1 for r in strat_results if r["category"] == cat), 4) if cat != "out_of_domain" else 0.0,
                    "hit_at_3": round(sum(1 for r in strat_results if r["category"] == cat and r["hit_3"]) / sum(1 for r in strat_results if r["category"] == cat), 4) if cat != "out_of_domain" else 0.0,
                    "false_acceptance": round(sum(1 for r in strat_results if r["category"] == cat and r["false_acceptance"]) / sum(1 for r in strat_results if r["category"] == cat), 4) if cat == "out_of_domain" else 0.0,
                }
                for cat in set(r["category"] for r in strat_results)
            },
            "context": {
                "avg_context_evidence_recall": round(sum(c["context_evidence_recall"] for c in strat_contexts if c["category"] != "out_of_domain") / len(non_ood), 4) if non_ood else 0.0,
                "avg_context_length": round(sum(c["context_length"] for c in strat_contexts) / total, 1),
                "ood_abstention_rate": round(sum(1 for c in strat_contexts if c["category"] == "out_of_domain" and c["has_abstention"]) / len(ood), 4) if ood else 0.0,
            }
        }

    summary_entry = {s: aggregate_metrics(results_by_strategy[s], context_results[s]) for s in strategies}
    summary_entry_file = ARTIFACTS_DIR / "entry_results_A_B_C.json"
    summary_entry_file.write_text(json.dumps(summary_entry, indent=2, ensure_ascii=False), encoding="utf-8")
    logger.info("Wrote entry results to %s", summary_entry_file)

    context_results_file = ARTIFACTS_DIR / "context_results_A_B_C.json"
    context_results_file.write_text(json.dumps({s: context_results[s] for s in strategies}, indent=2, ensure_ascii=False), encoding="utf-8")
    logger.info("Wrote context results to %s", context_results_file)

    # Latency and memory metrics
    latency_memory = {
        "memory_rss_mb": {
            "initial": mem_start,
            "final": mem_end,
            "delta": round(mem_end - mem_start, 2),
        },
        "latencies_ms": {
            s: {
                "count": len(latencies[s]),
                "mean": round(float(np.mean(latencies[s])), 2),
                "p50": round(float(np.percentile(latencies[s], 50)), 2),
                "p90": round(float(np.percentile(latencies[s], 90)), 2),
                "p95": round(float(np.percentile(latencies[s], 95)), 2),
                "max": round(float(np.max(latencies[s])), 2),
            }
            for s in strategies
        }
    }
    latency_file = ARTIFACTS_DIR / "latency_memory.json"
    latency_file.write_text(json.dumps(latency_memory, indent=2, ensure_ascii=False), encoding="utf-8")
    logger.info("Wrote latency and memory results to %s", latency_file)

    # Trace jsonl
    trace_file = ARTIFACTS_DIR / "trace.jsonl"
    with open(trace_file, "w", encoding="utf-8") as f:
        for rec in trace_records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    logger.info("Wrote %d trace records to %s", len(trace_records), trace_file)

    # Print summary table
    print("\n" + "=" * 80)
    print(f"{'Strategy':<12} | {'Hit@1':<8} | {'Hit@3':<8} | {'Ev Recall':<10} | {'Precision':<10} | {'False Acc':<10} | {'p50 (ms)':<8} | {'p95 (ms)':<8}")
    print("-" * 80)
    for s in strategies:
        ov = summary_entry[s]["overall"]
        lat = latency_memory["latencies_ms"][s]
        label = f"Strategy {s}"
        print(f"{label:<12} | {ov['hit_at_1']:<8.4f} | {ov['hit_at_3']:<8.4f} | {ov['evidence_recall']:<10.4f} | {ov['precision']:<10.4f} | {ov['false_acceptance_rate']:<10.4f} | {lat['p50']:<8.1f} | {lat['p95']:<8.1f}")
    print("=" * 80 + "\n")


if __name__ == "__main__":
    run_benchmark()
