"""
Script: deep_diagnose.py
Detailed analysis of the 12 non-passing cases.
"""
import sys
import json
import re
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from app.rag.models import GraphFact
from app.rag.answer_checks import answer_issues, unsupported_addition, _excerpt, _numbers, _quantities
from app.rag.graph_search import terms, phrase

ACCEPTANCE_DIR = Path("data/graph_optimization/acceptance_test_20261026")
with open(ACCEPTANCE_DIR / "answers.json", "r", encoding="utf-8") as f:
    answers = {a["case_id"]: a for a in json.load(f)}
with open(ACCEPTANCE_DIR / "gold.json", "r", encoding="utf-8") as f:
    gold = json.load(f)

def diagnose_case(cid):
    a = answers[cid]
    g = gold[cid]
    print("=" * 80)
    print(f"CASE: {cid}")
    print(f"QUESTION: {a['question']}")
    print(f"MODE: {a.get('answer_mode')}")
    print(f"ANSWER:\n{a.get('answer')}")
    print("-" * 40)
    facts = [GraphFact(**f) for f in a.get("retrieval", {}).get("graph_facts", [])]
    print(f"FACTS ({len(facts)}):")
    for i, f in enumerate(facts[:6], 1):
        print(f"  [{i}] ({f.score:.2f}) {f.source_doc} :: {f.fact}")
        print(f"      EV: {f.evidence[:100]}...")
    print("-" * 40)
    print("TESTING EXCERPT ON RETRIEVED FACTS:")
    print(_excerpt(facts, a['question'], 'EXCERPT:'))
    print("=" * 80 + "\n")

if __name__ == "__main__":
    cases = sys.argv[1:] if len(sys.argv) > 1 else [
        "acc_01_holiday_entitlement_vi",
        "acc_05_pension_grade8_matching_vi",
        "acc_29_holiday_notice_over_two_weeks_vi",
        "acc_33_pension_nmw_and_optout_vi",
        "acc_39_flexible_working_pay_and_pension_vi",
        "acc_42_housing_subsidy_claim_vi",
        "acc_45_tuition_fee_full_reimbursement_vi"
    ]
    for cid in cases:
        diagnose_case(cid)
