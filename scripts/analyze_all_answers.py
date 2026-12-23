"""
Script: analyze_all_answers.py
Examines all 50 cases and checks modes, key terms, numbers, forbidden terms.
"""
import sys
import json
import re

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

answers = json.load(open("data/graph_optimization/acceptance_test_20261026/answers.json", encoding="utf-8"))
gold = json.load(open("data/graph_optimization/acceptance_test_20261026/gold.json", encoding="utf-8"))

modes = {}
for a in answers:
    m = a.get("answer_mode", "unknown")
    modes[m] = modes.get(m, 0) + 1

print("Answer modes breakdown:")
for m, count in sorted(modes.items()):
    print(f"  {m}: {count}")

print("\nDetailed Case-by-case Overview:")
for idx, a in enumerate(answers, 1):
    cid = a["case_id"]
    g = gold.get(cid, {})
    ans = a.get("answer", "")
    mode = a.get("answer_mode")
    first_line = ans.replace("\n", " ")[:100]
    print(f"[{idx:02d}] {cid:<40} | Mode: {mode:<24} | {first_line}")
