"""
Script: collect_acceptance_answers.py
Purpose: Collect live application answers for the 50 frozen acceptance questions
         via POST /api/chat against http://127.0.0.1:8060.
Constraints:
- Reads frozen questions.json and validates SHA-256.
- Verifies health endpoint (Neo4j, scope hr-onboarding-agent, revision 17).
- Sequentially executes 50 questions with 2.5s pacing delay.
- Retries transient errors up to 2 times with backoff.
- Appends every raw attempt to raw_attempts.jsonl.
- Writes final answers dataset to answers.json.
- Never logs API keys or sensitive credentials.
"""

import sys
import time
import json
import hashlib
import urllib.request
import urllib.error
from pathlib import Path
from datetime import datetime, timezone

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

ACCEPTANCE_DIR = Path("data/graph_optimization/acceptance_test_20261026")
QUESTIONS_FILE = ACCEPTANCE_DIR / "questions.json"
MANIFEST_FILE = ACCEPTANCE_DIR / "frozen_manifest.json"
RAW_ATTEMPTS_FILE = ACCEPTANCE_DIR / "raw_attempts.jsonl"
ANSWERS_FILE = ACCEPTANCE_DIR / "answers.json"

BASE_URL = "http://127.0.0.1:8060"
CHAT_ENDPOINT = f"{BASE_URL}/api/chat"
HEALTH_ENDPOINT = f"{BASE_URL}/api/health"

MAX_RETRIES = 2
INTER_QUERY_DELAY_SEC = 2.5
RETRY_BACKOFFS = [5.0, 15.0]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def verify_prerequisites():
    if not QUESTIONS_FILE.exists():
        raise FileNotFoundError(f"Missing {QUESTIONS_FILE}")
    if not MANIFEST_FILE.exists():
        raise FileNotFoundError(f"Missing {MANIFEST_FILE}")

    with open(MANIFEST_FILE, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    expected_q_hash = manifest["dataset_hashes"]["questions_sha256"]
    actual_q_hash = sha256_file(QUESTIONS_FILE)
    if actual_q_hash != expected_q_hash:
        raise ValueError(
            f"Questions hash mismatch! Expected {expected_q_hash}, got {actual_q_hash}"
        )
    print(f"[*] questions.json SHA-256 verified: {actual_q_hash}")

    req = urllib.request.Request(HEALTH_ENDPOINT, method="GET")
    with urllib.request.urlopen(req, timeout=10) as resp:
        if resp.status != 200:
            raise RuntimeError(f"Health check failed with HTTP {resp.status}")
        health_data = json.loads(resp.read().decode("utf-8"))

    if health_data.get("status") != "healthy":
        raise RuntimeError(f"Application status is not healthy: {health_data}")
    if health_data.get("graph_scope") != "hr-onboarding-agent":
        raise RuntimeError(f"Unexpected graph scope: {health_data.get('graph_scope')}")
    if health_data.get("graph_revision") != 17:
        raise RuntimeError(f"Unexpected graph revision: {health_data.get('graph_revision')}")

    print(
        f"[*] Health verified: status={health_data.get('status')}, "
        f"scope={health_data.get('graph_scope')}, rev={health_data.get('graph_revision')}, "
        f"model={health_data.get('model')}"
    )


def sanitize_error(error_str: str) -> str:
    """Scrub potential sensitive keys/tokens from error messages."""
    import re
    cleaned = re.sub(r'AIza[0-9A-Za-z-_]{35}', '[REDACTED_API_KEY]', error_str)
    cleaned = re.sub(r'sk-[0-9A-Za-z-_]{20,}', '[REDACTED_SECRET]', cleaned)
    return cleaned


def collect():
    verify_prerequisites()

    with open(QUESTIONS_FILE, "r", encoding="utf-8") as f:
        questions = json.load(f)

    print(f"[*] Loaded {len(questions)} acceptance questions.")

    # Initialize raw_attempts file
    raw_attempts_fp = open(RAW_ATTEMPTS_FILE, "w", encoding="utf-8")

    answers = []
    consecutive_failures = 0

    for idx, item in enumerate(questions, start=1):
        case_id = item["id"]
        category = item["category"]
        query_text = item["question"]
        language = item.get("language", "vi")

        print(f"\n[{idx}/{len(questions)}] ({case_id}) [{category}] {query_text[:60]}...")

        payload = json.dumps({"message": query_text}).encode("utf-8")
        headers = {"Content-Type": "application/json"}

        success = False
        final_response_data = None
        case_attempts = 0

        for attempt in range(1, MAX_RETRIES + 2):
            case_attempts = attempt
            attempt_start = time.perf_counter()
            req = urllib.request.Request(CHAT_ENDPOINT, data=payload, headers=headers, method="POST")

            status_code = None
            error_msg = None
            response_body = None

            try:
                with urllib.request.urlopen(req, timeout=65) as resp:
                    status_code = resp.status
                    body_bytes = resp.read()
                    response_body = json.loads(body_bytes.decode("utf-8"))
                    success = True
                    final_response_data = response_body
            except urllib.error.HTTPError as e:
                status_code = e.code
                try:
                    err_bytes = e.read()
                    err_json = json.loads(err_bytes.decode("utf-8"))
                    error_msg = sanitize_error(json.dumps(err_json))
                except Exception:
                    error_msg = sanitize_error(str(e))
            except urllib.error.URLError as e:
                error_msg = sanitize_error(str(e.reason))
            except Exception as e:
                error_msg = sanitize_error(f"{type(e).__name__}: {str(e)}")

            latency_ms = round((time.perf_counter() - attempt_start) * 1000, 2)

            attempt_record = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "case_id": case_id,
                "attempt": attempt,
                "status_code": status_code,
                "latency_ms": latency_ms,
                "success": success,
                "error": error_msg,
                "response_keys": list(response_body.keys()) if response_body else None,
            }
            raw_attempts_fp.write(json.dumps(attempt_record, ensure_ascii=False) + "\n")
            raw_attempts_fp.flush()

            if success:
                consecutive_failures = 0
                answer_snippet = (final_response_data.get("answer", "")[:80] + "...").replace("\n", " ")
                print(f"    -> Attempt {attempt}: OK ({latency_ms} ms) | Answer: {answer_snippet}")
                break
            else:
                print(f"    -> Attempt {attempt} FAILED: HTTP {status_code} - {error_msg} ({latency_ms} ms)")
                if attempt <= MAX_RETRIES:
                    backoff = RETRY_BACKOFFS[attempt - 1]
                    print(f"    -> Backing off for {backoff} seconds...")
                    time.sleep(backoff)

        if not success:
            consecutive_failures += 1
            print(f"    [!] Case {case_id} FAILED all {case_attempts} attempts.")
            answer_record = {
                "case_id": case_id,
                "category": category,
                "question": query_text,
                "language": language,
                "status": "error",
                "attempts_count": case_attempts,
                "latency_ms": latency_ms,
                "answer": "",
                "sources": [],
                "retrieval": {},
                "answer_mode": "failed",
                "error": error_msg,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        else:
            retrieval_meta = final_response_data.get("retrieval", {})
            answer_record = {
                "case_id": case_id,
                "category": category,
                "question": query_text,
                "language": language,
                "status": "ok",
                "attempts_count": case_attempts,
                "latency_ms": latency_ms,
                "answer": final_response_data.get("answer", ""),
                "sources": final_response_data.get("sources", []),
                "retrieval": {
                    "strategy": retrieval_meta.get("strategy"),
                    "best_score": retrieval_meta.get("best_score"),
                    "used_context": retrieval_meta.get("used_context"),
                    "facts_count": len(retrieval_meta.get("graph_facts", [])),
                    "graph_facts": retrieval_meta.get("graph_facts", []),
                    "execution_ms": retrieval_meta.get("execution_ms"),
                    "graph_ms": retrieval_meta.get("graph_ms"),
                    "answer_mode": retrieval_meta.get("answer_mode"),
                    "llm_metrics": retrieval_meta.get("llm_metrics"),
                },
                "answer_mode": retrieval_meta.get("answer_mode", "unknown"),
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }

        answers.append(answer_record)

        if consecutive_failures >= 3:
            print("[CRITICAL] 3 consecutive failures encountered. Aborting acceptance run.")
            break

        # Inter-query delay
        time.sleep(INTER_QUERY_DELAY_SEC)

    raw_attempts_fp.close()

    with open(ANSWERS_FILE, "w", encoding="utf-8") as f:
        json.dump(answers, f, ensure_ascii=False, indent=2)

    answers_hash = sha256_file(ANSWERS_FILE)
    print(f"\n[+] Successfully saved {len(answers)} answers to {ANSWERS_FILE}")
    print(f"[+] answers.json SHA-256: {answers_hash}")


if __name__ == "__main__":
    collect()
