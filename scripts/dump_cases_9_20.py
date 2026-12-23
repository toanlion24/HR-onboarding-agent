import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

bench_file = Path("data/graph_optimization/multihop_20261027/benchmark_cases.json")
cases = json.loads(bench_file.read_text(encoding="utf-8"))

for c in cases[8:20]:
    print(f"=== {c['id']}: {c.get('category')} ===")
    print(f"Q: {c['question']}")
    print(f"Behavior: {c.get('expected_behavior', 'answer')}")
    print(f"Old Ref Docs: {c.get('reference_docs')}")
    print("Claims:", c.get("expected_claims"))
    print("Expected Answer:", c.get("expected_answer"))
    print()
