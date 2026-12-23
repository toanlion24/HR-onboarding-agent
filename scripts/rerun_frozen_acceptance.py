"""Collect the fixed 50-case acceptance set into a new, checkpointed run. No judge API."""
import argparse
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

# If running on host, ensure NEO4J_URI points to host mapped port if not explicitly set
if 'NEO4J_URI' not in os.environ or 'neo4j:7687' in os.environ.get('NEO4J_URI', ''):
    os.environ['NEO4J_URI'] = 'bolt://127.0.0.1:7688'

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.rag.neo4j_store import Neo4jStore
OLD = ROOT / 'data/graph_optimization/acceptance_test_20261026'
DEFAULT_OUT = ROOT / 'data/graph_optimization/acceptance_rerun_20261026_codex'
BASE = 'http://127.0.0.1:8060'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write_file(target_path, value):
    temp = target_path.with_suffix(target_path.suffix + '.tmp')
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
    temp.replace(target_path)


def request(path, payload=None, timeout=120):
    data = None if payload is None else json.dumps(payload).encode('utf-8')
    req = urllib.request.Request(BASE + path, data=data, headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return response.status, json.load(response)


def main(target_dir=None):
    if target_dir is None:
        parser = argparse.ArgumentParser(description='Run frozen acceptance test')
        parser.add_argument('--output-dir', default=str(DEFAULT_OUT), help='Target output directory')
        args = parser.parse_args()
        out = Path(args.output_dir).resolve()
    else:
        out = Path(target_dir).resolve()

    out.mkdir(parents=True, exist_ok=True)
    def write(name, value):
        write_file(out / name, value)

    for _ in range(15):
        try:
            _, health = request('/api/health', timeout=5)
            break
        except (OSError, urllib.error.URLError):
            time.sleep(2)
    else:
        raise RuntimeError('Application not ready after restart')
    assert health['status'] == 'healthy' and health['graph_revision'] == 17
    original = json.loads((OLD / 'frozen_manifest.json').read_text(encoding='utf-8'))
    for name in ('questions', 'gold'):
        data = (OLD / (name + '.json')).read_bytes()
        assert sha(data) == original['dataset_hashes'][name + '_sha256']
        target = out / (name + '.json')
        if target.exists():
            assert target.read_bytes() == data
        else:
            target.write_bytes(data)
    questions = json.loads((out / 'questions.json').read_text(encoding='utf-8'))
    state = Neo4jStore.state()
    fp = Neo4jStore.fingerprint()
    sources = {str(p.relative_to(ROOT / 'data/documents')): sha(p.read_bytes())
               for p in (ROOT / 'data/documents').rglob('*') if p.is_file()}
    relevant_scripts = [
        'scripts/rerun_frozen_acceptance.py',
        'scripts/review_approved_facts.py',
        'scripts/benchmark_retrieval_reproducible.py',
        'scripts/evaluate_graph_answers.py',
    ]
    manifest = {
        'health': health,
        'graph_state': state,
        'graph_fingerprint': fp,
        'code_sha256': {str(p.relative_to(ROOT)): sha(p.read_bytes()) for p in sorted((ROOT / 'app').rglob('*.py'))},
        'scripts_sha256': {s: sha((ROOT / s).read_bytes()) for s in relevant_scripts if (ROOT / s).exists()},
        'fixture_sha256': {name: sha((out / (name + '.json')).read_bytes()) for name in ('questions', 'gold')},
        'source_sha256': sources,
        'criteria': {'pass_min': 45, 'special_pass_min': 9, 'critical_max': 0},
        'method': 'Fixed development acceptance run after fallback/context fix; live application responses, direct AI review; no judge API.'
    }
    if (out / 'frozen_manifest.json').exists():
        assert json.loads((out / 'frozen_manifest.json').read_text(encoding='utf-8')) == manifest, 'Run inputs changed'
    else:
        write('frozen_manifest.json', manifest)
    answers = json.loads((out / 'answers.json').read_text(encoding='utf-8')) if (out / 'answers.json').exists() else []
    completed = {a['case_id'] for a in answers}
    failures = 0
    for i, case in enumerate(questions, 1):
        if case['id'] in completed:
            continue
        response = None
        for attempt in range(1, 4):
            start = time.perf_counter()
            record = {'case_id': case['id'], 'attempt': attempt, 'timestamp': datetime.now(timezone.utc).isoformat()}
            try:
                code, response = request('/api/chat', {'message': case['question']})
                record.update(http_status=code, response=response, success=True)
            except Exception as exc:
                # Error type/status only: do not expose provider credentials in error bodies.
                code = getattr(exc, 'code', None)
                record.update(http_status=code, error_type=type(exc).__name__, success=False)
            record['latency_ms'] = round((time.perf_counter() - start) * 1000, 2)
            with (out / 'raw_attempts.jsonl').open('a', encoding='utf-8') as f:
                f.write(json.dumps(record, ensure_ascii=False) + '\n')
            if response is not None:
                break
            if code is not None and code not in (408, 429, 500, 502, 503, 504):
                break
            if attempt < 3:
                time.sleep((5, 15)[attempt - 1])
        answer = {**case, 'case_id': case['id'], 'status': 'ok' if response is not None else 'blocked_api',
                  'attempts_count': attempt, 'latency_ms': record['latency_ms'], 'response': response}
        if response is not None:
            answer.update(answer=response.get('answer', ''), sources=response.get('sources', []),
                          retrieval=response.get('retrieval', {}), answer_mode=response.get('retrieval', {}).get('answer_mode', 'unknown'))
        answers.append(answer)
        write('answers.json', answers)
        failures = failures + 1 if response is None else 0
        print(f'{i}/50 {case["id"]}: {answer["status"]} {answer.get("answer_mode", "")} {record["latency_ms"]}ms', flush=True)
        if failures >= 3:
            break
        time.sleep(2.5)
    final_sources = {str(p.relative_to(ROOT / 'data/documents')): sha(p.read_bytes())
                     for p in (ROOT / 'data/documents').rglob('*') if p.is_file()}
    write('collection_verification.json', {
        'graph_fingerprint_after': Neo4jStore.fingerprint(),
        'graph_unchanged': fp == Neo4jStore.fingerprint(),
        'source_unchanged': sources == final_sources,
        'code_unchanged': manifest['code_sha256'] == {str(p.relative_to(ROOT)): sha(p.read_bytes()) for p in sorted((ROOT / 'app').rglob('*.py'))},
        'collected': len(answers),
        'successful': sum(a['status'] == 'ok' for a in answers),
        'pending': len(questions) - len(answers),
        'semantic_review': 'pending'
    })


if __name__ == '__main__':
    try:
        main()
    finally:
        Neo4jStore.close()
