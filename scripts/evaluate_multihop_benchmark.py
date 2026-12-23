"""Evaluation script comparing baseline vs multi-hop retrieval on benchmark cases."""
import argparse
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

from app.config import settings
from app.rag.graph_search import phrase
from app.rag.service import HRKnowledgeBase

ROOT = Path(__file__).resolve().parents[1]


def check_claims(text: str, expected_claims: list[str], forbidden_claims: list[str]) -> dict:
    folded_text = phrase(text)
    expected_matches = []
    for claim in expected_claims:
        claim_folded = phrase(claim)
        c_tokens = [t for t in claim_folded.split() if len(t) > 1 and t not in (
            "the", "of", "and", "in", "to", "a", "an", "is", "for", "la", "va", "cua", "trong", "cho"
        )]

        # Check condition conflicts (e.g. excluding vs including)
        if "excluding" in claim_folded and "including" in folded_text and "excluding" not in folded_text:
            continue
        if "bao gom" in claim_folded and "khong bao gom" in folded_text:
            continue
        if "khong bao gom" in claim_folded and "bao gom" in folded_text and "khong bao gom" not in folded_text:
            continue

        # Check for numbers in claim: all numbers in claim must appear in answer text
        claim_numbers = re.findall(r"\b\d+(?:[.,]\d+)?\b", claim)
        if claim_numbers:
            if not all(num in text for num in claim_numbers):
                continue

        # Check negation in text directly before or near claim subject
        is_negated = False
        for neg in ("does not provide", "do not provide", "cannot provide", "not provide", "khong cung cap", "khong co", "khong duoc"):
            if neg in folded_text:
                for tok in c_tokens[:3]:
                    if tok in folded_text:
                        is_negated = True
                        break
        if is_negated:
            continue

        # Lexical coverage is diagnostic only. Missing even one substantive
        # condition token must not count as a covered claim.
        matched_tokens = [t for t in c_tokens if t in folded_text]
        coverage_ratio = len(matched_tokens) / max(1, len(c_tokens))

        if claim_folded in folded_text or (coverage_ratio == 1 and len(matched_tokens) >= 2):
            expected_matches.append(claim)

    forbidden_matches = []
    for claim in forbidden_claims:
        if phrase(claim) in folded_text:
            forbidden_matches.append(claim)

    missing_claims = [c for c in expected_claims if c not in expected_matches]
    return {
        "expected_covered": len(expected_matches),
        "expected_total": len(expected_claims),
        "missing_claims": missing_claims,
        "forbidden_detected": forbidden_matches,
        "claim_coverage_rate": round(len(expected_matches) / max(1, len(expected_claims)), 2),
        "metric_kind": "lexical_coverage_not_correctness",
        "semantic_verdict": "needs_review",
    }


def evaluate_case(kb: HRKnowledgeBase, case: dict) -> dict:
    start_t = time.perf_counter()
    q = case["question"]
    try:
        res = kb.answer(q)
        elapsed = round(time.perf_counter() - start_t, 2)
        ans = res.get("answer", "")
        retrieval = res.get("retrieval", {})

        claim_eval = check_claims(ans, case.get("expected_claims", []), case.get("forbidden_claims", []))

        # Check citations against actual sources
        citations = [int(c) for c in re.findall(r"\[(\d+)\]", ans)]
        source_map = {}
        for index, source in enumerate(res.get("sources", []), 1):
            # Registry citations are explicit labels. Legacy citations describe
            # source locations; their numbers (e.g. a version/year) are not IDs.
            label = re.fullmatch(r'\[(\d+)\]', str(source.get('citation', '')).strip())
            identity = int(label.group(1)) if label else index
            source_map[identity] = source
        source_citations = set(source_map)

        valid_citations = bool(citations) and bool(source_citations) and all(c in source_citations for c in citations) and not retrieval.get("answer_checks")
        citation_support = []
        for block in re.split(r'\n+|(?<=[.!?])\s+', ans):
            refs = [int(c) for c in re.findall(r'\[(\d+)\]', block)]
            if not refs:
                continue
            claim = re.sub(r'\[\d+\]', '', block).strip()
            cited_sources = [source_map[c] for c in refs if c in source_map]
            lexical_support = check_citation_supports_claim(claim, cited_sources)
            citation_support.append({
                'claim': claim, 'citation_ids': refs,
                'verdict': 'invalid_citation' if any(c not in source_map for c in refs)
                    else ('needs_review' if lexical_support else 'unsupported'),
                'basis': 'lexical_screen_not_semantic_entailment',
            })

        # Behavior check for partial/missing cases
        behavior = case.get("expected_behavior", "answer")
        ans_folded = phrase(ans)
        if behavior == "partial":
            mentions_missing = any(kw in ans_folded for kw in (
                "chua thay", "chua co thong tin", "khong co thong tin", "lien he hr",
                "can hr xac nhan", "chua du can cu", "khong de cap", "not mentioned", "missing"
            ))
            behavior_correct = mentions_missing
        elif behavior == "clarify":
            behavior_correct = "clarification" in ans_folded or "clarify" in ans_folded or "?" in ans
        elif behavior == "abstain":
            behavior_correct = any(kw in ans_folded for kw in ("chua du can cu", "khong thuoc pham vi", "lien he hr", "not applicable"))
        elif behavior == "answer":
            behavior_correct = bool(ans.strip()) and not any(kw in ans_folded for kw in ("chua tim duoc bang chung", "no relevant context"))
        else:
            behavior_correct = "not_evaluated"

        return {
            "id": case["id"],
            "category": case.get("category", "unknown"),
            "question": q,
            "status": "success",
            "elapsed_seconds": elapsed,
            "answer": ans,
            "sources_count": len(res.get("sources", [])),
            "citations_found": citations,
            "valid_citations": valid_citations,
            "citation_support": citation_support,
            "semantic_verdict": "needs_review",
            "plan_mode": retrieval.get("multihop_trace", {}).get("plan_mode", "baseline_direct"),
            "search_calls": retrieval.get("multihop_trace", {}).get("search_calls", 1),
            "graph_ms": retrieval.get("graph_ms", 0.0),
            "llm_ms": retrieval.get("llm_ms", 0.0),
            "answer_mode": retrieval.get("answer_mode", "generated"),
            "claim_eval": claim_eval,
            "behavior_expected": behavior,
            "behavior_correct": behavior_correct,
            "error": None,
        }
    except Exception as exc:
        elapsed = round(time.perf_counter() - start_t, 2)
        return {
            "id": case["id"],
            "category": case.get("category", "unknown"),
            "question": q,
            "status": "error",
            "elapsed_seconds": elapsed,
            "answer": "",
            "error": f"{type(exc).__name__}: {exc}",
        }


def run_benchmark(cases_path: Path, output_path: Path, multihop: bool = False, limit: int = None):
    from scripts.validate_gold_benchmark import validate_gold_benchmark
    docs_folder = ROOT / "data/documents"
    is_valid, validation_errors = validate_gold_benchmark(cases_path, docs_folder)
    if not is_valid:
        print(f"ERROR: Gold benchmark dataset {cases_path} is INVALID ({len(validation_errors)} errors). Aborting benchmark execution.", flush=True)
        for err in validation_errors[:10]:
            print(f"  - {err}", flush=True)
        sys.exit(1)

    print(f"Loading cases from {cases_path}...", flush=True)
    raw_cases = json.loads(cases_path.read_text(encoding="utf-8"))
    if limit:
        cases = raw_cases[:limit]
    else:
        cases = raw_cases

    # Configure multihop setting
    settings.multihop_enabled = multihop
    mode_label = "candidate_multihop" if multihop else "baseline_direct"
    print(f"Running benchmark in mode: {mode_label} ({len(cases)} cases)...", flush=True)

    kb = HRKnowledgeBase()
    results = []
    consecutive_errors = 0

    for idx, case in enumerate(cases, 1):
        print(f"[{idx}/{len(cases)}] Evaluating {case['id']} ({case.get('category')})...", flush=True)
        res = evaluate_case(kb, case)
        results.append(res)

        if res["status"] == "error":
            consecutive_errors += 1
            print(f"  FAILED: {res['error']}", flush=True)
            if consecutive_errors >= 3:
                print("Stopping early: 3 consecutive errors encountered (possible API outage).", flush=True)
                break
        else:
            consecutive_errors = 0
            cov = res.get("claim_eval", {}).get("claim_coverage_rate", 0.0)
            print(f"  OK: elapsed={res['elapsed_seconds']}s, claims={cov*100:.0f}%, mode={res.get('plan_mode')}", flush=True)

        # Checkpoint after each case
        output_path.parent.mkdir(parents=True, exist_ok=True)
        checkpoint = {
            "mode": mode_label,
            "timestamp": datetime.now().isoformat(),
            "total_cases": len(cases),
            "completed_cases": len(results),
            "results": results,
        }
        output_path.write_text(json.dumps(checkpoint, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        time.sleep(1.0)  # Rate limit cooldown

    summary = compute_benchmark_summary(results, mode_label=mode_label)
    print(f"\n--- Benchmark Summary ({mode_label}) ---")
    print(json.dumps(summary, indent=2))
    return checkpoint


def check_citation_supports_claim(claim: str, sources: list[dict]) -> bool:
    """Lexical triage only: True requires review, never means verified support."""
    claim_words = [w for w in phrase(claim).split() if len(w) > 3 and w not in ("trong", "khong", "duoc", "thoi", "gian")]
    if not claim_words or not sources:
        return False
    for s in sources:
        text = phrase(f"{s.get('fact', '')} {s.get('title', '')} {s.get('evidence', '')} {s.get('context', '')}")
        matches = sum(1 for w in claim_words if w in text)
        if matches >= max(1, int(len(claim_words) * 0.5)):
            return True
    return False


def compute_benchmark_summary(results: list[dict], mode_label: str = "benchmark") -> dict:
    successful = [r for r in results if r.get("status") == "success"]
    if not successful:
        return {
            "mode": mode_label,
            "total_attempted": len(results),
            "successful_cases": 0,
            "behavior_accuracy_by_group": {
                "answer": "not_evaluated",
                "partial": "not_evaluated",
                "abstain": "not_evaluated",
                "clarify": "not_evaluated"
            }
        }

    groups = {}
    for r in successful:
        b = r.get("behavior_expected", "unknown")
        groups.setdefault(b, []).append(r)

    behavior_acc_by_group = {}
    for b in ("answer", "partial", "abstain", "clarify"):
        if b in groups and len(groups[b]) > 0:
            acc = round(sum(1 for r in groups[b] if r.get("behavior_correct") is True) / len(groups[b]), 2)
            behavior_acc_by_group[b] = acc
        else:
            behavior_acc_by_group[b] = "not_evaluated"

    avg_elapsed = round(sum(r["elapsed_seconds"] for r in successful) / len(successful), 2)
    avg_coverage = round(sum(r.get("claim_eval", {}).get("claim_coverage_rate", 0.0) for r in successful) / len(successful), 2)
    forbidden_count = sum(len(r.get("claim_eval", {}).get("forbidden_detected", [])) for r in successful)
    valid_citation_acc = round(sum(1 for r in successful if r.get("valid_citations") is True) / len(successful), 2)

    return {
        "mode": mode_label,
        "coverage_metric_kind": "lexical_coverage_not_correctness",
        "total_attempted": len(results),
        "successful_cases": len(successful),
        "average_elapsed_seconds": avg_elapsed,
        "average_claim_coverage": avg_coverage,
        "forbidden_claims_total": forbidden_count,
        "valid_citation_rate": valid_citation_acc,
        "behavior_accuracy_by_group": behavior_acc_by_group,
    }


def compare_paired_benchmarks(baseline_results: list[dict], candidate_results: list[dict]) -> dict:
    b_map = {r["id"]: r for r in baseline_results if r.get("status") == "success"}
    c_map = {r["id"]: r for r in candidate_results if r.get("status") == "success"}
    common_ids = sorted(list(set(b_map.keys()) & set(c_map.keys())))

    if not common_ids:
        return {
            "common_cases_count": 0,
            "baseline_success_total": len(b_map),
            "candidate_success_total": len(c_map),
            "delta_claim_coverage": 0.0,
            "delta_behavior_accuracy": 0.0
        }

    b_common = [b_map[cid] for cid in common_ids]
    c_common = [c_map[cid] for cid in common_ids]

    b_cov = sum(r.get("claim_eval", {}).get("claim_coverage_rate", 0.0) for r in b_common) / len(common_ids)
    c_cov = sum(r.get("claim_eval", {}).get("claim_coverage_rate", 0.0) for r in c_common) / len(common_ids)

    b_beh = sum(1 for r in b_common if r.get("behavior_correct") is True) / len(common_ids)
    c_beh = sum(1 for r in c_common if r.get("behavior_correct") is True) / len(common_ids)

    return {
        "common_cases_count": len(common_ids),
        "common_case_ids": common_ids,
        "baseline_coverage": round(b_cov, 2),
        "candidate_coverage": round(c_cov, 2),
        "delta_claim_coverage": round(c_cov - b_cov, 2),
        "baseline_behavior_accuracy": round(b_beh, 2),
        "candidate_behavior_accuracy": round(c_beh, 2),
        "delta_behavior_accuracy": round(c_beh - b_beh, 2),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", type=Path, default=ROOT / "data/graph_optimization/multihop_fix_20261027/benchmark_cases_v2.json")
    parser.add_argument("--output", type=Path, default=ROOT / "data/graph_optimization/multihop_fix_20261027/benchmark_results.json")
    parser.add_argument("--multihop", action="store_true")
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()

    run_benchmark(args.cases, args.output, multihop=args.multihop, limit=args.limit)
