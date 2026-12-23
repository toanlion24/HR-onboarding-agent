"""Paired live service evaluation, checkpointed and read-only against Neo4j."""
import gzip
import hashlib
import json
import logging
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from openai import OpenAI
from app.config import settings
from app.rag.neo4j_store import Neo4jStore
from app.rag.service import HRKnowledgeBase

# The scripts folder may come from a different image version. This runner uses
# only current mounted application code and validates the frozen gold itself.
gold_path = ROOT/'data/graph_optimization/multihop_fix_20261027/benchmark_cases_v2.json'
cases = json.loads(gold_path.read_text(encoding='utf-8'))
if len(cases) != 30 or len({c['id'] for c in cases}) != 30:
    raise RuntimeError('Expected 30 unique cases')
for case in cases:
    for name in case['reference_docs']:
        source = settings.documents_dir/name
        content = source.read_text(encoding='utf-8')
        if hashlib.sha256(content.encode('utf-8')).hexdigest() != case['source_hashes'][name]:
            raise RuntimeError('Gold source hash mismatch: ' + name)
    for evidence in case['evidence_passages']:
        if evidence['passage'] not in (settings.documents_dir/evidence['doc']).read_text(encoding='utf-8'):
            raise RuntimeError('Gold passage mismatch: ' + case['id'])

stamp = datetime.now(timezone(timedelta(hours=7))).strftime('%Y%m%d_%H%M%S')
out = settings.data_dir/'graph_optimization'/f'codex_paired_30_{stamp}'
out.mkdir(parents=True, exist_ok=False)

def dump(name, obj):
    path = out/name
    tmp = path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2, default=str), encoding='utf-8')
    tmp.replace(path)

files = sorted(set(ROOT.joinpath('app').rglob('*.py')) |
               set(settings.documents_dir.rglob('*')))  # only files below
files = [p for p in files if p.is_file()] + [gold_path, Path(__file__)]
def hashes():
    return {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
frozen_hashes = hashes()
dump('file_hashes_before.json', frozen_hashes)
dump('cases_frozen.json', cases)

def snapshot(name):
    graph = Neo4jStore.export()
    for node in graph['nodes']:
        node['labels'] = sorted(node['labels'])
    graph['nodes'].sort(key=lambda n:n['id'])
    graph['relationships'].sort(key=lambda r:json.dumps(r, sort_keys=True, default=str))
    payload = json.dumps(graph, sort_keys=True, ensure_ascii=False, separators=(',', ':'), default=str).encode('utf-8')
    with gzip.open(out/name, 'wb') as handle:
        handle.write(payload)
    return {'sha256': hashlib.sha256(payload).hexdigest(),
            'nodes':len(graph['nodes']), 'relationships':len(graph['relationships'])}

before_state = Neo4jStore.state()
before_graph = snapshot('graph_before.json.gz')
gateway_log = logging.FileHandler(out/'gateway.log', encoding='utf-8')
logging.getLogger('app.rag.llm_gateway').addHandler(gateway_log)
kb = HRKnowledgeBase.__new__(HRKnowledgeBase)  # Do not call ensure_schema.
kb.client = OpenAI(base_url=settings.llm_base_url, api_key=settings.api_key,
                   timeout=settings.llm_request_timeout, max_retries=0)
kb.fallback_client = (OpenAI(base_url=settings.llm_fallback_base_url,
    api_key=settings.llm_fallback_api_key, timeout=settings.llm_request_timeout,
    max_retries=0) if settings.llm_fallback_base_url else None)
report = {'started_at': stamp, 'intended_cases':30, 'intended_service_calls':60,
    'model':settings.llm_model, 'fallback_model':settings.llm_fallback_model,
    'settings': {k:getattr(settings,k) for k in (
        'multihop_max_requirements','multihop_max_search_calls','multihop_max_expansion_rounds',
        'multihop_per_query_limit','multihop_context_max_chars','llm_request_timeout',
        'llm_total_timeout','llm_max_retries','llm_reasoning_effort')},
    'graph_before':before_graph,
    'graph_state_before':{'generation':before_state['generation'],'revision':before_state['revision']},
    'status':'running', 'results':[]}
print(json.dumps({'output_dir':str(out),'revision':before_state['revision'],'calls':60}), flush=True)
failures = 0
try:
    for index, case in enumerate(cases, 1):
        state = Neo4jStore.state()
        if hashes() != frozen_hashes or state['generation'] != before_state['generation']:
            report['status'] = 'aborted_snapshot_changed'
            break
        # Alternate first mode to reduce systematic cache/order bias. Providers
        # still may differ because cooldown/fallback is part of the real system.
        order = ('baseline', 'candidate') if index % 2 else ('candidate', 'baseline')
        for mode in order:
            settings.multihop_enabled = mode == 'candidate'
            row = {'id':case['id'],'category':case['category'],'mode':mode,
                'question':case['question'],'expected_behavior':case['expected_behavior'],
                'sequence_index':len(report['results'])+1}
            print(json.dumps({'started':row['sequence_index'],'id':case['id'],'mode':mode},ensure_ascii=False),flush=True)
            started = time.perf_counter()
            try:
                row['response'] = kb.answer(case['question'], history=[])
                row['status'] = 'completed'
                failures = 0
            except Exception as exc:
                row.update(status='error', error_type=type(exc).__name__,
                    error_code=getattr(exc,'code',None), provider_status=getattr(exc,'provider_status',None),
                    attempts=getattr(exc,'attempts',None))
                failures += 1
            row['elapsed_seconds'] = round(time.perf_counter()-started,3)
            report['results'].append(row)
            dump('answers.json', report)
            print(json.dumps({'completed':row['sequence_index'],'id':case['id'],'mode':mode,
                'status':row['status'],'seconds':row['elapsed_seconds'],
                'provider':row.get('response',{}).get('retrieval',{}).get('provider'),
                'answer_mode':row.get('response',{}).get('retrieval',{}).get('answer_mode')}),flush=True)
            if failures >= 3:
                report['status'] = 'stopped_three_consecutive_errors'
                break
            time.sleep(1)
        if report['status'] != 'running':
            break
    else:
        report['status'] = 'collection_complete'
finally:
    state = Neo4jStore.state()
    report['graph_state_after'] = {'generation':state['generation'],'revision':state['revision']}
    report['graph_after'] = snapshot('graph_after.json.gz')
    report['graph_full_snapshot_unchanged'] = report['graph_before'] == report['graph_after']
    report['files_unchanged'] = hashes() == frozen_hashes
    dump('answers.json', report)
    for mode in ('baseline','candidate'):
        dump(mode+'.json', {'mode':mode,'results':[r for r in report['results'] if r['mode']==mode]})
    kb.client.close()
    if kb.fallback_client:
        kb.fallback_client.close()
    Neo4jStore.close()
    logging.getLogger('app.rag.llm_gateway').removeHandler(gateway_log)
    gateway_log.close()
    print(json.dumps({'finished':True,'status':report['status'],'collected':len(report['results']),
        'graph_unchanged':report['graph_full_snapshot_unchanged'],'files_unchanged':report['files_unchanged']}),flush=True)
