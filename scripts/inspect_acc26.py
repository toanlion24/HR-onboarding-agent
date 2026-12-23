import json
import sys

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

a = json.load(open("data/graph_optimization/acceptance_test_20261026/answers.json", encoding="utf-8"))[25]
print("Case:", a["case_id"])
print("Question:", a["question"])
print("Answer:", a["answer"])
facts = a["retrieval"]["graph_facts"]
print(f"Total retrieved facts: {len(facts)}")
for i, f in enumerate(facts, 1):
    ev = f.get("evidence", "")
    chunk = f.get("chunk_context", "")
    print(f"[{i}] {f.get('source_doc')} :: {f.get('fact')}")
    if "compressed" in ev or "compressed" in chunk:
        print("   >>> FOUND 'compressed' in this fact!")
        print("   EV:", ev)
        print("   CHUNK:", chunk)
