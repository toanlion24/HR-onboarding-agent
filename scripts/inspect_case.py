"""
Script: inspect_case.py
Inspect answers and compare against gold rubric.
"""
import sys
import json

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

def inspect_cases(start_idx, end_idx):
    answers = json.load(open("data/graph_optimization/acceptance_test_20261026/answers.json", encoding="utf-8"))
    gold = json.load(open("data/graph_optimization/acceptance_test_20261026/gold.json", encoding="utf-8"))
    
    for a in answers[start_idx:end_idx]:
        cid = a["case_id"]
        g = gold.get(cid, {})
        print("=" * 80)
        print(f"CASE [{a['case_id']}] ({a['category']}) - Mode: {a['answer_mode']}")
        print(f"Q: {a['question']}")
        print("-" * 40)
        print("ANSWER:")
        print(a["answer"])
        print("-" * 40)
        print("SOURCES CITED IN ANSWER:")
        for idx, s in enumerate(a.get("sources", []), 1):
            src_name = s.get("source") or s.get("name") or "unknown"
            title = s.get("title") or s.get("citation") or ""
            print(f"  [{idx}] {src_name} - {title}")
        print("-" * 40)
        print("GOLD REQUIRED POINTS:")
        for pt in g.get("required_points", []):
            print(f"  * {pt}")
        print("CONDITIONS/EXCEPTIONS:")
        print(f"  {g.get('conditions_exceptions')}")
        print("NUMERICAL VALUES:")
        print(f"  {g.get('numerical_values')}")
        print("FORBIDDEN CLAIMS:")
        for fc in g.get("forbidden_claims", []):
            print(f"  ! {fc}")
        print("=" * 80)
        print()

if __name__ == "__main__":
    start = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    end = int(sys.argv[2]) if len(sys.argv) > 2 else 5
    inspect_cases(start, end)
