"""HTTP retrieval smoke and post-deploy graph verification; no LLM calls."""
import json
from pathlib import Path
import sys
import urllib.request
import urllib.parse
import urllib.error

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.config import settings
from scripts.verify_retrieval_release import snapshot, sha, dump


def main():
    output = ROOT / 'data/codex_retrieval_release_final_20261103'
    records = []
    cases = [('page', '/'), ('health', '/api/health'),
             ('pension_minimum_en_retest', '/api/graph/search?' + urllib.parse.urlencode({
                 'q': 'What is the minimum pension contribution across all grades?', 'limit': 10})),
             ('tech_approval', '/api/graph/search?' + urllib.parse.urlencode({
                 'q': 'Who approves TechScheme applications and when?', 'limit': 10}))]
    for name, path in cases:
        request = urllib.request.Request('http://127.0.0.1:8060' + path)
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                raw = response.read().decode('utf-8')
                record = {'name': name, 'status': response.status}
                if name != 'page':
                    record['response'] = json.loads(raw)
                records.append(record)
        except urllib.error.HTTPError as exc:
            records.append({'name': name, 'status': exc.code, 'response': exc.read().decode('utf-8')})
    dump(output / 'http_smoke.json', records)
    settings.neo4j_uri = 'bolt://127.0.0.1:7688'
    after = snapshot(output / 'graph_post_deployment.json.gz')
    before = json.loads((output / 'graph_verification.json').read_text(encoding='utf-8'))['before']
    runtime_hashes = {str(p.relative_to(ROOT)): sha(p) for p in (ROOT / 'app').rglob('*.py')}
    dump(output / 'deployed_verification.json', {'llm_calls_in_smoke': 0,
        'graph_unchanged_since_benchmark': before == after, 'graph': after,
        'runtime_hashes': runtime_hashes,
        'note': 'HTTP exception handlers and startup warm-up were finalized after component benchmark; retrieval core unchanged.'})
    print(json.dumps([{'name': r['name'], 'status': r['status']} for r in records]))


if __name__ == '__main__':
    main()
