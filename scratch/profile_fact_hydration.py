"""Read-only plan comparison for batch Fact hydration."""
import json
from pathlib import Path
import sys
import time
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.config import settings
from app.rag.neo4j_store import Neo4jStore
from app.rag.semantic_linking import HYDRATE_FACTS

settings.neo4j_uri = 'bolt://127.0.0.1:7688'
rows = json.loads((ROOT / 'data/codex_retrieval_release_final_20261103/results.json').read_text(encoding='utf-8'))
case = next(r for r in rows if r['id'] == 'pension_minimum_en' and r['strategy'] == 'B')
ids = [int(f['graph_id']) for f in case['selected_facts']]
replacement = HYDRATE_FACTS
old_query = HYDRATE_FACTS.replace('MATCH (f:HRGraphV2:Fact', 'UNWIND $fact_ids AS fid\nMATCH (f:HRGraphV2:Fact', 1).replace('WHERE f.id IN $fact_ids', 'WHERE f.id = fid')


def cost(plan):
    return plan.get('dbHits', 0) + sum(cost(child) for child in plan.get('children', []))


out = {}
for label, query in [('before', old_query), ('single_scan', replacement), ('before_warm', old_query), ('single_scan_warm', replacement)]:
    def run(tx):
        started = time.monotonic()
        result = tx.run('PROFILE ' + query, fact_ids=ids, scope=settings.neo4j_scope,
                        status='approved', as_of='2026-11-03', ambiguous=[])
        facts = result.data()
        profile = result.consume().profile
        return {'db_hits': cost(profile), 'elapsed_ms': round((time.monotonic()-started)*1000, 2),
                'returned_ids': sorted(f['row']['id'] for f in facts)}
    out[label] = Neo4jStore.read(run)
out['same_ids'] = out['before']['returned_ids'] == out['single_scan']['returned_ids']
path = ROOT / 'data/codex_retrieval_release_final_20261103/hydration_profile_repeated.json'
path.write_text(json.dumps(out, indent=2), encoding='utf-8')
print(json.dumps(out))
