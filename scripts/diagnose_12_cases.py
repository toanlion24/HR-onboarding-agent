"""
Script: diagnose_12_cases.py
Performs end-to-end evidence trace for the 12 non-passing cases.
"""

import sys
import json
import re
from pathlib import Path

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

ACCEPTANCE_DIR = Path("data/graph_optimization/acceptance_test_20261026")
ANSWERS_FILE = ACCEPTANCE_DIR / "answers.json"
GOLD_FILE = ACCEPTANCE_DIR / "gold.json"
QUESTIONS_FILE = ACCEPTANCE_DIR / "questions.json"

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

def load_data():
    with open(ANSWERS_FILE, "r", encoding="utf-8") as f:
        answers = {a["case_id"]: a for a in json.load(f)}
    with open(GOLD_FILE, "r", encoding="utf-8") as f:
        gold = json.load(f)
    return answers, gold

def inspect_case(case_id, answer_obj, gold_obj):
    print("=" * 80)
    print(f"CASE: {case_id} ({answer_obj.get('category')})")
    print(f"QUESTION: {answer_obj.get('question')}")
    print(f"ANSWER MODE: {answer_obj.get('answer_mode')}")
    print(f"FINAL ANSWER:\n{answer_obj.get('answer')}")
    print("-" * 40)
    print(f"GOLD EXPECTED BEHAVIOR: {gold_obj.get('expected_behavior')}")
    print("GOLD REQUIRED POINTS:")
    for pt in gold_obj.get("required_points", []):
        print(f"  * {pt}")
    print(f"GOLD DOCUMENTS: {gold_obj.get('gold_documents')}")
    print("-" * 40)
    
    retrieval = answer_obj.get("retrieval", {})
    facts = retrieval.get("graph_facts", [])
    print(f"RETRIEVED FACTS COUNT: {len(facts)}")
    for idx, f in enumerate(facts[:5], 1):
        print(f"  [{idx}] Doc: {f.get('source_doc')} | Score: {f.get('score')}")
        print(f"      Fact: ({f.get('source_node')}) --[{f.get('relation')}]--> ({f.get('target_node')})")
        print(f"      Evidence: {f.get('evidence')[:120]}...")
    if len(facts) > 5:
        print(f"  ... and {len(facts) - 5} more facts.")
        
    # Check if gold docs exist in retrieved facts
    gold_docs = gold_obj.get("gold_documents", [])
    retrieved_docs = {f.get("source_doc") for f in facts}
    print(f"Gold docs in retrieved facts: {set(gold_docs) & retrieved_docs} / Expected: {gold_docs}")
    print("=" * 80)
    print()

def main():
    answers, gold = load_data()
    for cid in TARGET_CASES:
        inspect_case(cid, answers[cid], gold[cid])

if __name__ == "__main__":
    main()
