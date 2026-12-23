import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

ROOT = Path(__file__).resolve().parents[1]

for name in ['graph_retrieval_gold.json', 'graph_retrieval_holdout.json', 'graph_optimization_holdout.json']:
    p = ROOT / 'tests/fixtures' / name
    if p.exists():
        data = json.loads(p.read_text(encoding='utf-8'))
        print(f"=== {name} ({len(data)} cases) ===")
        for c in data:
            print(f"ID: {c['id']}")
            print(f"  kind: {c.get('kind')}")
            print(f"  Q: {c.get('question')}")
            print(f"  Expected: {c.get('expected_answer')}")
            print(f"  Quote: {c.get('source_quote')}")
            print()
