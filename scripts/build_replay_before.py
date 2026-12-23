"""
Script: build_replay_before.py
Extracts the baseline replay state for the 12 cases before fixes.
"""

import json
from pathlib import Path
from datetime import datetime, timezone

TARGET_DIR = Path("data/graph_optimization/diagnosis_and_fixes_20261026")
ACCEPTANCE_DIR = Path("data/graph_optimization/acceptance_test_20261026")

TARGET_CASES = [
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
    "acc_48_ambiguous_equipment_budget_en",
]

with open(ACCEPTANCE_DIR / "answers.json", "r", encoding="utf-8") as f:
    answers = {a["case_id"]: a for a in json.load(f)}

with open(ACCEPTANCE_DIR / "review_decisions.json", "r", encoding="utf-8") as f:
    decisions = {d["case_id"]: d for d in json.load(f)}

replay_entries = []
for cid in TARGET_CASES:
    a = answers[cid]
    d = decisions[cid]
    facts = a.get("retrieval", {}).get("graph_facts", [])
    replay_entries.append({
        "case_id": cid,
        "category": a.get("category"),
        "question": a.get("question"),
        "language": a.get("language"),
        "decision_before": d.get("decision"),
        "answer_mode_before": a.get("answer_mode"),
        "answer_before": a.get("answer"),
        "root_cause_before": d.get("root_cause"),
        "retrieved_facts_count": len(facts),
        "top_retrieved_docs": list(dict.fromkeys(f.get("source_doc") for f in facts[:5])),
        "top_facts": [
            f"({f.get('source_node')}) --[{f.get('relation')}]--> ({f.get('target_node')})"
            for f in facts[:3]
        ]
    })

out_file = TARGET_DIR / "replay_before.json"
with open(out_file, "w", encoding="utf-8") as f:
    json.dump({
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "total_cases": len(replay_entries),
        "cases": replay_entries
    }, f, ensure_ascii=False, indent=2)

print(f"Generated {out_file} with {len(replay_entries)} baseline entries.")
