import json
import sys

sys.stdout.reconfigure(encoding='utf-8')

with open('data/artifacts_embedding_bfs_retrieval_20261103/traversal_trace.jsonl', 'r', encoding='utf-8') as f:
    traces = [json.loads(line) for line in f]

multi_traces = [t for t in traces if t.get('category') == 'multi_intent']
print(f"Total multi_intent traces: {len(multi_traces)}")

with open('data/artifacts_embedding_bfs_retrieval_20261103/cases_frozen.json', 'r', encoding='utf-8') as f:
    cases = {c['id']: c for c in json.load(f)}

for t in multi_traces:
    cid = t['case_id']
    case = cases[cid]
    print(f"\nCase {cid}: resolved={t['multihop_resolved']}")
    print(f"  Q: {t['question']}")
    print(f"  Ref docs: {case.get('reference_docs')}")
    print(f"  Expected ev: {case.get('expected_evidence_groups')}")
    print(f"  Depth dist: {t.get('depth_distribution')}")
    print(f"  Bridges: {t.get('bridge_entities_used')[:3]}")
