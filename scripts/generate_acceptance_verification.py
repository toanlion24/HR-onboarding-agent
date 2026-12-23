"""
Script: generate_acceptance_verification.py
Generates data/graph_optimization/acceptance_test_20261026/verification.json
with accurate SHA-256 hashes of all artifacts and acceptance metadata.
"""

import sys
import json
import hashlib
from pathlib import Path
from datetime import datetime, timezone

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

ACCEPTANCE_DIR = Path("data/graph_optimization/acceptance_test_20261026")
VERIFICATION_FILE = ACCEPTANCE_DIR / "verification.json"

FILES_TO_HASH = [
    "acceptance_plan.md",
    "frozen_manifest.json",
    "questions.json",
    "gold.json",
    "raw_attempts.jsonl",
    "answers.json",
    "review_decisions.json",
    "case_scores.csv",
    "demo_script.md",
    "report.md"
]

def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()

def generate():
    hashes = {}
    for filename in FILES_TO_HASH:
        p = ACCEPTANCE_DIR / filename
        if not p.exists():
            raise FileNotFoundError(f"Missing expected file: {p}")
        hashes[filename] = sha256_file(p)

    with open(ACCEPTANCE_DIR / "review_decisions.json", "r", encoding="utf-8") as f:
        decisions = json.load(f)

    total_cases = len(decisions)
    pass_cnt = sum(1 for d in decisions if d["decision"] == "PASS")
    partial_cnt = sum(1 for d in decisions if d["decision"] == "PARTIAL")
    fail_cnt = sum(1 for d in decisions if d["decision"] == "FAIL")
    critical_cnt = sum(1 for d in decisions if d["critical_error"])
    
    special_cases = [d for d in decisions if d["category"] in ("unsupported", "underspecified")]
    special_pass = sum(1 for d in special_cases if d["decision"] == "PASS")

    verdict = "PASS" if pass_cnt >= 45 and special_pass >= 9 and critical_cnt == 0 else "FAIL"

    data = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "purpose": "Final Project Acceptance Verification Manifest",
        "verdict": verdict,
        "verdict_vietnamese": "ĐẠT" if verdict == "PASS" else "CHƯA ĐẠT",
        "acceptance_criteria_evaluation": {
            "total_cases": {
                "threshold": 50,
                "actual": total_cases,
                "passed": total_cases == 50
            },
            "pass_rate": {
                "threshold_pct": 90.0,
                "threshold_count": 45,
                "actual_count": pass_cnt,
                "actual_pct": round(pass_cnt / total_cases * 100, 2),
                "passed": pass_cnt >= 45
            },
            "special_cases_rate": {
                "threshold_count": 9,
                "total_special": len(special_cases),
                "actual_count": special_pass,
                "passed": special_pass >= 9
            },
            "critical_errors": {
                "threshold": 0,
                "actual": critical_cnt,
                "passed": critical_cnt == 0
            }
        },
        "breakdown_by_category": {
            "single_topic": {
                "total": sum(1 for d in decisions if d["category"] == "single_topic"),
                "pass": sum(1 for d in decisions if d["category"] == "single_topic" and d["decision"] == "PASS"),
                "partial": sum(1 for d in decisions if d["category"] == "single_topic" and d["decision"] == "PARTIAL"),
                "fail": sum(1 for d in decisions if d["category"] == "single_topic" and d["decision"] == "FAIL")
            },
            "multi_part": {
                "total": sum(1 for d in decisions if d["category"] == "multi_part"),
                "pass": sum(1 for d in decisions if d["category"] == "multi_part" and d["decision"] == "PASS"),
                "partial": sum(1 for d in decisions if d["category"] == "multi_part" and d["decision"] == "PARTIAL"),
                "fail": sum(1 for d in decisions if d["category"] == "multi_part" and d["decision"] == "FAIL")
            },
            "unsupported": {
                "total": sum(1 for d in decisions if d["category"] == "unsupported"),
                "pass": sum(1 for d in decisions if d["category"] == "unsupported" and d["decision"] == "PASS"),
                "partial": sum(1 for d in decisions if d["category"] == "unsupported" and d["decision"] == "PARTIAL"),
                "fail": sum(1 for d in decisions if d["category"] == "unsupported" and d["decision"] == "FAIL")
            },
            "underspecified": {
                "total": sum(1 for d in decisions if d["category"] == "underspecified"),
                "pass": sum(1 for d in decisions if d["category"] == "underspecified" and d["decision"] == "PASS"),
                "partial": sum(1 for d in decisions if d["category"] == "underspecified" and d["decision"] == "PARTIAL"),
                "fail": sum(1 for d in decisions if d["category"] == "underspecified" and d["decision"] == "FAIL")
            }
        },
        "breakdown_by_language": {
            "vietnamese": {
                "total": sum(1 for d in decisions if d["language"] == "vi"),
                "pass": sum(1 for d in decisions if d["language"] == "vi" and d["decision"] == "PASS")
            },
            "english": {
                "total": sum(1 for d in decisions if d["language"] == "en"),
                "pass": sum(1 for d in decisions if d["language"] == "en" and d["decision"] == "PASS")
            }
        },
        "root_causes_summary": {
            "fallback_over_sensitive": sum(1 for d in decisions if d.get("root_cause") == "fallback_over_sensitive"),
            "model_uncertainty_or_lack_disambiguation": sum(1 for d in decisions if "model" in d.get("root_cause", "")),
            "retrieval_missing_fact": sum(1 for d in decisions if d.get("root_cause") == "retrieval_missing_fact")
        },
        "system_and_graph_state": {
            "scope": "hr-onboarding-agent",
            "revision": 17,
            "generation": "0444f6d3edca4be4bc65704191c023bb",
            "fingerprint": "57feea083cb4b99462a0c59326ad44b91d63b9936d2691f28ee5d7cac92188cc",
            "nodes_count": 15373,
            "model": "gemini-3.5-flash-lite",
            "fallback_model": "openai/gpt-oss-120b",
            "search_engine": "graph-neo4j-ranked-v4"
        },
        "artifact_hashes": hashes,
        "reviewer": "Agent Antigravity (AI direct semantic review)"
    }

    with open(VERIFICATION_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print(f"[+] Successfully wrote verification manifest to {VERIFICATION_FILE}")
    print(f"[+] Verification SHA-256: {sha256_file(VERIFICATION_FILE)}")

if __name__ == "__main__":
    generate()
