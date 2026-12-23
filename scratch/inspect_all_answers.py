import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
new_answers = json.loads((ROOT / 'data/graph_optimization/acceptance_after_context_fix_20261026_1416/answers.json').read_text(encoding='utf-8'))
gold = json.loads((ROOT / 'data/graph_optimization/acceptance_after_context_fix_20261026_1416/gold.json').read_text(encoding='utf-8'))
codex_decisions = {d['case_id']: d for d in json.loads((ROOT / 'data/graph_optimization/acceptance_rerun_20261026_codex/review_decisions.json').read_text(encoding='utf-8'))}

lines = []
for i, a in enumerate(new_answers, 1):
    cid = a['case_id']
    g = gold[cid]
    c_dec = codex_decisions.get(cid, {})
    lines.append(f"Case {i:02d}: {cid}")
    lines.append(f"Category: {a.get('category')}")
    lines.append(f"Question: {a.get('question')}")
    lines.append(f"Codex Verdict: {c_dec.get('verdict')} | Codex Mode: {c_dec.get('answer_mode')}")
    lines.append(f"Codex Reason: {c_dec.get('reason')}")
    lines.append(f"New Mode: {a.get('answer_mode')}")
    lines.append(f"New Answer: {a.get('answer')}")
    lines.append(f"Sources Count: {len(a.get('sources', []))}")
    lines.append(f"Gold Required Points: {json.dumps(g.get('required_points'), ensure_ascii=False)}")
    lines.append("-" * 80)

(ROOT / 'scratch/all_50_comparison.txt').write_text("\n".join(lines), encoding='utf-8')
print("Wrote scratch/all_50_comparison.txt")
