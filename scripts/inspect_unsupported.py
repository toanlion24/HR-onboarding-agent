import json
import sys

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

answers = json.load(open("data/graph_optimization/acceptance_test_20261026/answers.json", encoding="utf-8"))

for idx in [41, 44]: # acc_42 and acc_45
    a = answers[idx]
    print("=" * 80)
    print("Case:", a["case_id"])
    print("Question:", a["question"])
    print("Mode:", a["answer_mode"])
    print("Answer:\n", a["answer"])
    print("Facts:")
    for i, f in enumerate(a["retrieval"]["graph_facts"][:5], 1):
        print(f"  [{i}] ({f.get('score'):.2f}) {f.get('source_doc')} :: {f.get('fact')}")
        print("      EV:", f.get("evidence")[:100])
    print()
