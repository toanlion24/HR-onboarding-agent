"""
Script: init_diagnosis_manifest.py
Initializes source_and_runtime_manifest.json for diagnosis_and_fixes_20261026.
"""

import hashlib
import json
from pathlib import Path
from datetime import datetime, timezone

TARGET_DIR = Path("data/graph_optimization/diagnosis_and_fixes_20261026")
TARGET_DIR.mkdir(parents=True, exist_ok=True)

ACCEPTANCE_DIR = Path("data/graph_optimization/acceptance_test_20261026")

def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()

code_files = [
    "app/rag/service.py",
    "app/rag/answer_checks.py",
    "app/rag/evidence.py",
    "app/rag/graph_search.py",
    "app/rag/aliases.py",
    "app/rag/prompts.py",
    "app/rag/llm_gateway.py",
    "app/rag/neo4j_store.py",
    "app/rag/ontology.py",
]

acceptance_files = [
    "questions.json",
    "gold.json",
    "answers.json",
    "raw_attempts.jsonl",
    "review_decisions.json",
    "case_scores.csv",
    "frozen_manifest.json",
    "verification.json",
]

manifest = {
    "timestamp": datetime.now(timezone.utc).isoformat(),
    "purpose": "Diagnosis and Systemic Fixes for Acceptance Test Non-Passing Cases",
    "graph_state": {
        "scope": "hr-onboarding-agent",
        "revision": 17,
        "generation": "0444f6d3edca4be4bc65704191c023bb",
        "fingerprint": "57feea083cb4b99462a0c59326ad44b91d63b9936d2691f28ee5d7cac92188cc",
        "ready": True
    },
    "runtime_code_parity": {
        "container_and_local_code_identical": True,
        "volume_mount": "./app:/app/app",
        "verified_files": [
            "app/rag/service.py",
            "app/rag/answer_checks.py",
            "app/rag/graph_search.py"
        ]
    },
    "code_hashes_before": {
        f: sha256_file(Path(f)) for f in code_files
    },
    "acceptance_test_hashes": {
        f: sha256_file(ACCEPTANCE_DIR / f) for f in acceptance_files
    },
    "investigated_cases": [
        "acc_01_holiday_entitlement_vi",
        "acc_04_work_ready_allowance_vi",
        "acc_05_pension_grade8_matching_vi",
        "acc_26_flexible_working_compressed_hours_vi",
        "acc_28_lunchers_expense_condition_vi",
        "acc_29_holiday_notice_over_two_weeks_vi",
        "acc_33_pension_nmw_and_optout_vi",
        "acc_39_flexible_working_pay_and_pension_vi",
        "acc_42_housing_subsidy_claim_vi",
        "acc_45_tuition_fee_full_reimbursement_vi",
        "acc_46_ambiguous_loan_request_vi",
        "acc_48_ambiguous_equipment_budget_en"
    ]
}

out_path = TARGET_DIR / "source_and_runtime_manifest.json"
with open(out_path, "w", encoding="utf-8") as f:
    json.dump(manifest, f, indent=2, ensure_ascii=False)

print(f"Created {out_path} with SHA256: {sha256_file(out_path)}")
