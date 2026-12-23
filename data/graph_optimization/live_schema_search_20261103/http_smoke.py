"""Verify the restarted app, preserving original graph snapshots and flags."""
import json
import sys
from pathlib import Path
import httpx
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from app.config import settings
from app.rag.neo4j_store import Neo4jStore
from scripts.verify_live_schema_search import snapshot

here = Path(__file__).parent
report = {}
with httpx.Client(base_url='http://127.0.0.1:8060', timeout=65) as client:
    health = client.get('/api/health')
    report['health'] = {'status': health.status_code, 'body': health.json()}
    for name, question in (
        ('ambiguous_leave', 'Nếu nghỉ trên 2 tuần thì phải báo trước bao lâu?'),
        ('tech_approval', 'Ai xét duyệt đơn TechScheme và đơn được xét vào lúc nào?')):
        response = client.post('/api/chat', json={'message': question, 'history': []})
        report[name] = {'http_status': response.status_code, 'body': response.json()}
settings.neo4j_uri = 'bolt://127.0.0.1:7688'
final = snapshot(here/'graph_after_app_restart.json.gz')
original = json.loads((here/'retrieval/results.json').read_text(encoding='utf-8'))['graph_before']
report['graph_unchanged_after_app_restart'] = final == original
(here/'http_smoke.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
Neo4jStore.close()
sys.stdout.reconfigure(encoding='utf-8')
print(json.dumps({'health': report['health']['status'], 'graph_unchanged': final == original,
                 'clarification': report['ambiguous_leave']['body'].get('retrieval', {}).get('intent'),
                 'tech_http': report['tech_approval']['http_status'],
                 'tech_answer': report['tech_approval']['body'].get('answer')}, ensure_ascii=False))
