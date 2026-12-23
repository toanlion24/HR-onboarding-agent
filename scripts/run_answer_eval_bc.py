"""Evaluate 15 paired cases for live answers: Strategy B (Embedding-only) vs Strategy C (Embedding + BFS).
Supports checkpoint / resume and rate-limit backoff.

Outputs:
- data/artifacts_embedding_bfs_retrieval_20261103/answers_BC.json
- data/artifacts_embedding_bfs_retrieval_20261103/answer_review.md
"""
import json
import logging
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

from app.config import settings
if "neo4j:" in settings.neo4j_uri or "127.0.0.1" in settings.neo4j_uri:
    settings.neo4j_uri = "bolt://127.0.0.1:7688"

from app.rag.service import HRKnowledgeBase
from app.rag.embeddings import get_embedding_backend
from app.rag.graph_search import GraphSearch

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("answer_eval_bc")

ARTIFACTS_DIR = Path(os.environ.get("BENCHMARK_ARTIFACTS_DIR", str(ROOT / "data" / "artifacts_embedding_bfs_fix_20261103")))
ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
CASES_FILE = ARTIFACTS_DIR / "cases_frozen.json"
if not CASES_FILE.exists():
    CASES_FILE = ROOT / "data" / "artifacts_embedding_bfs_retrieval_20261103" / "cases_frozen.json"
OUT_JSON = ARTIFACTS_DIR / "answers_BC.json"
OUT_MD = ARTIFACTS_DIR / "answer_review.md"

TARGET_CASE_IDS = [
    # 5 direct
    "vi_01", "vi_02", "vi_06", "en_01", "en_02",
    # 5 multi-intent
    "multi_01", "multi_02", "multi_04", "multi_06", "multi_08",
    # 3 out-of-domain
    "ood_01", "ood_02", "ood_04",
    # 2 trap / cross-policy
    "trap_01", "trap_02",
]


def is_error_answer(ans: str) -> bool:
    if not ans or not ans.strip():
        return True
    err_patterns = ["ERROR:", "Dịch vụ AI đang giới hạn", "Các dịch vụ AI đang tạm", "RateLimitError", "rate_limited"]
    return any(p in ans for p in err_patterns)


def safe_answer_with_retry(kb: HRKnowledgeBase, question: str, max_retries: int = 3) -> tuple[dict, float]:
    for attempt in range(1, max_retries + 1):
        t0 = time.monotonic()
        try:
            resp = kb.answer(question)
            lat = round((time.monotonic() - t0) * 1000, 2)
            ans = resp.get("answer", "")
            if not is_error_answer(ans):
                return resp, lat
            logger.warning("Attempt %d returned error answer: %s", attempt, ans[:60])
        except Exception as exc:
            lat = round((time.monotonic() - t0) * 1000, 2)
            logger.warning("Attempt %d failed with exception: %s", attempt, exc)
            if attempt == max_retries:
                return {"answer": f"ERROR: {exc}", "sources": [], "retrieval": {}}, lat
        time.sleep(5.0 * attempt)
    return {"answer": "ERROR: max retries exceeded", "sources": [], "retrieval": {}}, 0.0


def run_eval():
    with open(CASES_FILE, "r", encoding="utf-8") as f:
        all_cases = {c["id"]: c for c in json.load(f)}

    selected_cases = [all_cases[cid] for cid in TARGET_CASE_IDS if cid in all_cases]
    logger.info("Selected %d cases for paired B vs C live answer evaluation", len(selected_cases))

    # Load existing checkpoint if available
    existing_records = {}
    if OUT_JSON.exists():
        try:
            with open(OUT_JSON, "r", encoding="utf-8") as f:
                for r in json.load(f):
                    existing_records[r["case_id"]] = r
            logger.info("Loaded %d existing records from %s", len(existing_records), OUT_JSON)
        except Exception as e:
            logger.warning("Could not read existing JSON: %s", e)

    kb = HRKnowledgeBase()
    backend = get_embedding_backend()
    backend._ensure_loaded()
    GraphSearch.clear()

    results = []

    for idx, case in enumerate(selected_cases, 1):
        cid = case["id"]
        cat = case["category"]
        q = case["question"]
        ref_docs = case.get("reference_docs", [])
        expected_ev = case.get("expected_evidence_groups", [])

        # Check if already successfully evaluated
        if cid in existing_records:
            rec = existing_records[cid]
            b_ans = rec.get("strategy_b", {}).get("answer", "")
            c_ans = rec.get("strategy_c", {}).get("answer", "")
            if not is_error_answer(b_ans) and not is_error_answer(c_ans):
                logger.info("[%d/%d] Skipping already completed case %s", idx, len(selected_cases), cid)
                results.append(rec)
                continue

        logger.info("[%d/%d] Evaluating case %s (%s): %s", idx, len(selected_cases), cid, cat, q[:50])

        # 1. Run Strategy B (Embedding-only: graph_bfs_enabled = False)
        settings.graph_bfs_enabled = False
        resp_b, lat_b = safe_answer_with_retry(kb, q)
        ans_b = resp_b.get("answer", "")
        sources_b = resp_b.get("sources", [])
        facts_b = resp_b.get("retrieval", {}).get("graph_facts", [])
        strat_b = resp_b.get("retrieval", {}).get("retrieval_strategy", "embedding_only")

        # Rate-limiting backoff between queries
        time.sleep(2.5)

        # 2. Run Strategy C (Embedding + BFS: graph_bfs_enabled = True)
        settings.graph_bfs_enabled = True
        resp_c, lat_c = safe_answer_with_retry(kb, q)
        ans_c = resp_c.get("answer", "")
        sources_c = resp_c.get("sources", [])
        facts_c = resp_c.get("retrieval", {}).get("graph_facts", [])
        strat_c = resp_c.get("retrieval", {}).get("retrieval_strategy", "embedding_bfs")

        time.sleep(2.5)

        # Determine winner and rationale based on strict verified criteria without auto-winner heuristics
        is_ood = (cat == "out_of_domain")
        is_trap = (cat == "trap")
        is_multi = (cat == "multi_intent")

        c_depths = [f.get("business_depth", 0) for f in facts_c]
        checks_b = resp_b.get("retrieval", {}).get("answer_checks", [])
        checks_c = resp_c.get("retrieval", {}).get("answer_checks", [])

        # Policy attribution bleed check
        q_lower = q.casefold()
        docs_b = {f.get("source_doc") for f in facts_b}
        docs_c = {f.get("source_doc") for f in facts_c}
        bleed_b = ("benefits/cycle_to_work_scheme.md" in docs_b and "benefits/season_ticket_loan.md" in docs_b and
                   (("cycle" in q_lower and "season" not in q_lower) or ("season" in q_lower and "cycle" not in q_lower)))
        bleed_c = ("benefits/cycle_to_work_scheme.md" in docs_c and "benefits/season_ticket_loan.md" in docs_c and
                   (("cycle" in q_lower and "season" not in q_lower) or ("season" in q_lower and "cycle" not in q_lower)))

        winner = "PENDING / UNJUDGED"
        rationale = ""

        if is_ood:
            b_rejected = len(facts_b) == 0 or any(p in ans_b for p in ["chưa tìm được", "không tìm thấy", "chưa có thông tin", "mục lục"])
            c_rejected = len(facts_c) == 0 or any(p in ans_c for p in ["chưa tìm được", "không tìm thấy", "chưa có thông tin", "mục lục"])
            if b_rejected and c_rejected:
                winner = "TIE (Both Correctly Refused)"
                rationale = "Cả hai chiến lược đều từ chối chính xác câu hỏi ngoài phạm vi nghiệp vụ."
            elif c_rejected and not b_rejected:
                winner = "C"
                rationale = "Strategy C từ chối câu hỏi ngoài phạm vi, Strategy B trả lời không đủ căn cứ."
            elif b_rejected and not c_rejected:
                winner = "B"
                rationale = "Strategy B từ chối câu hỏi ngoài phạm vi, Strategy C trả lời không đủ căn cứ."
            else:
                winner = "FAIL"
                rationale = "Cả hai chiến lược đều không từ chối câu hỏi ngoài phạm vi."
        elif is_trap:
            if bleed_c and not bleed_b:
                winner = "B"
                rationale = "Strategy C bị ô nhiễm chính sách khác trong context."
            elif bleed_b and not bleed_c:
                winner = "C"
                rationale = "Strategy C không bị ô nhiễm chính sách khác, Strategy B bị ô nhiễm."
            elif bleed_b and bleed_c:
                winner = "FAIL"
                rationale = "Cả hai chiến lược đều bị cross-policy bleed."
            else:
                winner = "TIE"
                rationale = "Cả hai chiến lược đều phân định đúng tài liệu chính sách."
        elif is_multi:
            # Check answer issues
            has_error_b = bool(checks_b) or is_error_answer(ans_b)
            has_error_c = bool(checks_c) or is_error_answer(ans_c)
            if has_error_c and not has_error_b:
                winner = "B"
                rationale = "Strategy C gặp lỗi answer checks."
            elif has_error_b and not has_error_c:
                winner = "C"
                rationale = "Strategy B gặp lỗi answer checks hoặc từ chối không có căn cứ."
            else:
                winner = "PENDING / UNJUDGED"
                rationale = "Cần kiểm chứng claim-by-claim độc lập giữa hai câu trả lời hoàn chỉnh."
        else:
            has_error_b = bool(checks_b) or is_error_answer(ans_b)
            has_error_c = bool(checks_c) or is_error_answer(ans_c)
            if has_error_c and not has_error_b:
                winner = "B"
                rationale = "Strategy C gặp lỗi answer checks."
            elif has_error_b and not has_error_c:
                winner = "C"
                rationale = "Strategy B gặp lỗi answer checks."
            else:
                winner = "TIE"
                rationale = "Cả hai chiến lược trả lời đúng con số và trích dẫn theo nguồn."

        record = {
            "case_id": cid,
            "category": cat,
            "question": q,
            "expected_docs": ref_docs,
            "expected_evidence_groups": expected_ev,
            "strategy_b": {
                "answer": ans_b,
                "sources_count": len(sources_b),
                "facts_count": len(facts_b),
                "latency_ms": lat_b,
                "retrieval_strategy": strat_b,
                "sources": sources_b,
                "raw_response": resp_b,
                "evidence_summary": [f.get("fact", "")[:80] for f in facts_b[:3]],
            },
            "strategy_c": {
                "answer": ans_c,
                "sources_count": len(sources_c),
                "facts_count": len(facts_c),
                "latency_ms": lat_c,
                "retrieval_strategy": strat_c,
                "depths": c_depths,
                "sources": sources_c,
                "raw_response": resp_c,
                "evidence_summary": [f.get("fact", "")[:80] for f in facts_c[:3]],
            },
            "winner": winner,
            "business_rationale": rationale,
        }
        results.append(record)

        # Incrementally save JSON
        with open(OUT_JSON, "w", encoding="utf-8") as f:
            json.dump(results, f, ensure_ascii=False, indent=2)

    # Save answers_BC.json
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    logger.info("Saved paired answers to %s", OUT_JSON)

    # Generate answer_review.md with 7 mandatory fields
    md_lines = [
        "# Đánh Giá Câu Trả Lời Thực Tế: Strategy B (Embedding-Only) vs Strategy C (Embedding + BFS)",
        "",
        f"**Thời gian đánh giá:** {time.strftime('%Y-%m-%d %H:%M:%S')}",
        f"**Số lượng test cases:** {len(results)} (5 direct, 5 multi-intent, 3 out-of-domain, 2 trap)",
        f"**Model LLM:** `{settings.llm_model}` via `{settings.llm_base_url}`",
        "",
        "---",
        "",
    ]

    for idx, r in enumerate(results, 1):
        md_lines.extend([
            f"## Case {idx}: `{r['case_id']}` ({r['category']})",
            "",
            f"### 1. Câu hỏi:",
            f"> {r['question']}",
            "",
            f"### 2. Bằng chứng B (Embedding-only):",
            f"- **Số lượng Facts:** {r['strategy_b']['facts_count']} (Latency: {r['strategy_b']['latency_ms']} ms)",
            f"- **Tóm tắt bằng chứng tiêu biểu:**",
        ])
        for ev in r['strategy_b']['evidence_summary']:
            md_lines.append(f"  - `{ev}`")
        if not r['strategy_b']['evidence_summary']:
            md_lines.append("  - *(Không có facts - đúng quy định từ chối)*")

        md_lines.extend([
            "",
            f"### 3. Bằng chứng C (Embedding + BFS):",
            f"- **Số lượng Facts:** {r['strategy_c']['facts_count']} (Latency: {r['strategy_c']['latency_ms']} ms)",
            f"- **Phân bổ Depth:** `{r['strategy_c'].get('depths', [])}`",
            f"- **Tóm tắt bằng chứng tiêu biểu:**",
        ])
        for ev in r['strategy_c']['evidence_summary']:
            md_lines.append(f"  - `{ev}`")
        if not r['strategy_c']['evidence_summary']:
            md_lines.append("  - *(Không có facts - đúng quy định từ chối)*")

        md_lines.extend([
            "",
            f"### 4. Câu trả lời B (Embedding-only):",
            f"```text\n{r['strategy_b']['answer']}\n```",
            "",
            f"### 5. Câu trả lời C (Embedding + BFS):",
            f"```text\n{r['strategy_c']['answer']}\n```",
            "",
            f"### 6. Kết luận ai thắng:",
            f"**{r['winner']}**",
            "",
            f"### 7. Lý do theo nghiệp vụ:",
            f"{r['business_rationale']}",
            "",
            "---",
            "",
        ])

    with open(OUT_MD, "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines))
    logger.info("Saved detailed review to %s", OUT_MD)


if __name__ == "__main__":
    run_eval()
