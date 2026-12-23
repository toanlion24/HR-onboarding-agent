"""
Print full answer and gold requirements for specific cases.
"""
import sys
import json

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

answers = json.load(open("data/graph_optimization/acceptance_test_20261026/answers.json", encoding="utf-8"))
gold = json.load(open("data/graph_optimization/acceptance_test_20261026/gold.json", encoding="utf-8"))

start = int(sys.argv[1]) if len(sys.argv) > 1 else 0
end = int(sys.argv[2]) if len(sys.argv) > 2 else len(answers)

for i in range(start, end):
    a = answers[i]
    cid = a["case_id"]
    g = gold.get(cid, {})
    print(f"=== [{i+1:02d}] {cid} ({a['category']}) ===")
    print(f"Q: {a['question']}")
    print(f"MODE: {a.get('answer_mode')}")
    print(f"ANSWER:\n{a.get('answer')}")
    print("-" * 40)
    print("GOLD REQUIRED POINTS:")
    for pt in g.get("required_points", []):
        print(f"  * {pt}")
    print(f"GOLD CONDITIONS: {g.get('conditions_exceptions')}")
    print(f"GOLD NUMBERS: {g.get('numerical_values')}")
    print("GOLD FORBIDDEN:")
    for fc in g.get("forbidden_claims", []):
        print(f"  ! {fc}")
    print("=" * 60 + "\n")
