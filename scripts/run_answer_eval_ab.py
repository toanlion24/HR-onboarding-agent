"""Generate live A/B answers for 15 representative cases (Lexical vs Semantic Entry).

Outputs:
- data/artifacts_semantic_graph_entry_20261103/answers_AB.json
- data/artifacts_semantic_graph_entry_20261103/answer_review.md
"""
import json
import logging
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import settings
if "neo4j:" in settings.neo4j_uri or "127.0.0.1" in settings.neo4j_uri:
    settings.neo4j_uri = "bolt://127.0.0.1:7688"

from app.rag.service import HRKnowledgeBase
from app.rag.embeddings import get_embedding_backend
from app.rag.graph_search import GraphSearch

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("answer_eval_ab")

ARTIFACTS_DIR = ROOT / "data" / "artifacts_semantic_graph_entry_20261103"
ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
CASES_FILE = ROOT / "data" / "semantic_benchmark" / "cases_frozen.json"

TARGET_CASE_IDS = [
    # 5 Vietnamese
    "vi_01", "vi_02", "vi_05", "vi_06", "vi_08",
    # 4 English
    "en_01", "en_02", "en_05", "en_08",
    # 3 Multi-intent
    "multi_01", "multi_03", "multi_05",
    # 2 Out-of-domain
    "ood_01", "ood_02",
    # 1 Trap
    "trap_01",
]


def run_answer_eval():
    with open(CASES_FILE, "r", encoding="utf-8") as f:
        all_cases = {c["id"]: c for c in json.load(f)}

    selected_cases = [all_cases[cid] for cid in TARGET_CASE_IDS if cid in all_cases]
    logger.info("Selected %d representative cases for live answer evaluation", len(selected_cases))

    # Initialize KB and warm up backend
    kb = HRKnowledgeBase()
    backend = get_embedding_backend()
    backend._ensure_loaded()
    GraphSearch.clear()

    eval_records = []

    for idx, case in enumerate(selected_cases, 1):
        cid = case["id"]
        cat = case["category"]
        q = case["question"]
        ref_docs = case.get("reference_docs", [])
        expected_ev = case.get("expected_evidence_groups", [])

        logger.info("[%d/%d] Generating A/B for %s: %s", idx, len(selected_cases), cid, q[:50])

        # Run Strategy A (Lexical)
        settings.semantic_entry_enabled = False
        t0 = time.monotonic()
        try:
            resp_a = kb.answer(q)
            lat_a = round((time.monotonic() - t0) * 1000, 2)
            ans_a = resp_a.get("answer", "")
            citations_a = resp_a.get("citations", [])
            retrieval_path_a = resp_a.get("retrieval_path", "graph")
        except Exception as e:
            logger.error("Error generating answer A for %s: %s", cid, e)
            ans_a = f"ERROR: {e}"
            citations_a = []
            lat_a = 0.0
            retrieval_path_a = "error"

        # Rate-limiting backoff between live LLM calls
        time.sleep(1.0)

        # Run Strategy C (Semantic Entry)
        settings.semantic_entry_enabled = True
        settings.semantic_entry_mode = "entity_and_fact"
        t0 = time.monotonic()
        try:
            resp_c = kb.answer(q)
            lat_c = round((time.monotonic() - t0) * 1000, 2)
            ans_c = resp_c.get("answer", "")
            citations_c = resp_c.get("citations", [])
            retrieval_path_c = resp_c.get("retrieval_path", "graph_semantic")
        except Exception as e:
            logger.error("Error generating answer C for %s: %s", cid, e)
            ans_c = f"ERROR: {e}"
            citations_c = []
            lat_c = 0.0
            retrieval_path_c = "error"

        # Rate-limiting backoff
        time.sleep(1.0)

        eval_records.append({
            "case_id": cid,
            "category": cat,
            "question": q,
            "reference_docs": ref_docs,
            "expected_evidence": expected_ev,
            "strategy_a": {
                "answer": ans_a,
                "citations": citations_a,
                "latency_ms": lat_a,
                "retrieval_path": retrieval_path_a,
            },
            "strategy_c": {
                "answer": ans_c,
                "citations": citations_c,
                "latency_ms": lat_c,
                "retrieval_path": retrieval_path_c,
            }
        })

    # Save answers_AB.json
    out_json = ARTIFACTS_DIR / "answers_AB.json"
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(eval_records, f, ensure_ascii=False, indent=2)
    logger.info("Wrote %s", out_json)

    # Generate answer_review.md
    md_lines = [
        "# Live A/B Answer Evaluation Report",
        "",
        "This evaluation compares end-to-end answers produced by **Strategy A (Lexical Graph Baseline)** vs **Strategy C (Semantic Sidecar Graph Entry)** across 15 representative cases.",
        "",
        "## Summary Overview",
        "",
        "| Case ID | Category | Strategy A Quality | Strategy C Quality | Verdict |",
        "|---|---|---|---|---|",
    ]

    for r in eval_records:
        cid = r["case_id"]
        cat = r["category"]
        ans_a = r["strategy_a"]["answer"]
        ans_c = r["strategy_c"]["answer"]

        # Simple automated verdict check
        has_ab_a = "Chưa xác định được đoạn nguồn" in ans_a or "không có thông tin" in ans_a.lower()
        has_ab_c = "Chưa xác định được đoạn nguồn" in ans_c or "không có thông tin" in ans_c.lower()

        if cat == "out_of_domain":
            verdict = "Both correctly abstain" if (has_ab_a and has_ab_c) else ("C correctly abstains" if has_ab_c else "Check")
        else:
            if has_ab_a and not has_ab_c:
                verdict = "Strategy C Superior (A abstains)"
            elif not has_ab_a and not has_ab_c:
                verdict = "Both Answered"
            else:
                verdict = "Review Needed"

        md_lines.append(f"| `{cid}` | {cat} | {'Abstains/Generic' if has_ab_a else 'Answered'} | {'Abstains/Generic' if has_ab_c else 'Answered'} | {verdict} |")

    md_lines.extend([
        "",
        "---",
        "",
        "## Detailed Case-by-Case Analysis",
        "",
    ])

    for idx, r in enumerate(eval_records, 1):
        cid = r["case_id"]
        cat = r["category"]
        q = r["question"]
        sa = r["strategy_a"]
        sc = r["strategy_c"]

        md_lines.extend([
            f"### Case {idx}: `{cid}` ({cat})",
            "",
            f"**Question**: {q}",
            "",
            f"**Expected Documents**: `{r['reference_docs']}`",
            f"**Expected Evidence**: `{r['expected_evidence']}`",
            "",
            "#### Strategy A (Lexical Baseline)",
            f"- **Latency**: {sa['latency_ms']} ms",
            f"- **Citations**: {sa['citations']}",
            "- **Answer**:",
            f"> {sa['answer'].replace(chr(10), chr(10) + '> ')}",
            "",
            "#### Strategy C (Semantic Sidecar Entry)",
            f"- **Latency**: {sc['latency_ms']} ms",
            f"- **Citations**: {sc['citations']}",
            "- **Answer**:",
            f"> {sc['answer'].replace(chr(10), chr(10) + '> ')}",
            "",
            "---",
            "",
        ])

    out_md = ARTIFACTS_DIR / "answer_review.md"
    out_md.write_text("\n".join(md_lines), encoding="utf-8")
    logger.info("Wrote %s", out_md)


if __name__ == "__main__":
    run_answer_eval()
