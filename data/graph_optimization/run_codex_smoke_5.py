"""Five live application-service calls; no schema setup, ingestion or graph writes."""
import json
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from openai import OpenAI
from app.config import settings
from app.rag.neo4j_store import Neo4jStore
from app.rag.service import HRKnowledgeBase

stamp = datetime.now(timezone(timedelta(hours=7))).strftime('%Y%m%d_%H%M%S')
output = settings.data_dir / 'graph_optimization' / f'codex_smoke_5_{stamp}'
output.mkdir(parents=True, exist_ok=False)
settings.multihop_enabled = True  # Isolated process; no .env or running-service change.
kb = HRKnowledgeBase.__new__(HRKnowledgeBase)
kb.client = OpenAI(base_url=settings.llm_base_url, api_key=settings.api_key,
                   timeout=settings.llm_request_timeout, max_retries=0)
kb.fallback_client = (OpenAI(base_url=settings.llm_fallback_base_url,
    api_key=settings.llm_fallback_api_key, timeout=settings.llm_request_timeout,
    max_retries=0) if settings.llm_fallback_base_url else None)
before = Neo4jStore.state()
cases = [
    ('simple', 'Work Ready có ngân sách bao nhiêu?'),
    ('multi_intent', 'Work Ready và Cycle to Work có hạn mức bao nhiêu?'),
    ('eligibility', 'Tôi đang thử việc có được vay vé mùa không?'),
    ('partial', 'Điều kiện vay vé mùa là gì và ai phê duyệt?'),
    ('follow_up', 'Vậy tối đa được vay bao nhiêu?'),
]
report = {'started_at': stamp, 'model': settings.llm_model,
    'fallback_model': settings.llm_fallback_model, 'multihop_enabled_in_process': True,
    'graph_before': {'generation': before['generation'], 'revision': before['revision']},
    'cases': []}
history = []
print(json.dumps({'output_dir': str(output), 'revision': before['revision']}, ensure_ascii=False), flush=True)
try:
    for index, (identity, question) in enumerate(cases, 1):
        print(json.dumps({'started_case': index, 'id': identity, 'question': question}, ensure_ascii=False), flush=True)
        start = perf_counter()
        row = {'id': identity, 'question': question, 'history_sent': history if identity == 'follow_up' else []}
        try:
            result = kb.answer(question, history=row['history_sent'])
            row.update(status='completed', elapsed_seconds=round(perf_counter()-start, 3), response=result)
            if identity == 'partial':
                history = [{'role': 'user', 'content': question},
                           {'role': 'assistant', 'content': result['answer']}]
            trace = result.get('retrieval', {})
            print(json.dumps({'completed_case': index, 'seconds': row['elapsed_seconds'],
                'strategy': trace.get('strategy'), 'provider': trace.get('provider'),
                'answer_mode': trace.get('answer_mode'), 'answer': result['answer']}, ensure_ascii=False), flush=True)
        except Exception as exc:
            row.update(status='error', elapsed_seconds=round(perf_counter()-start, 3),
                error_type=type(exc).__name__, error_code=getattr(exc, 'code', None),
                http_status=getattr(exc, 'status_code', None))
            print(json.dumps({'failed_case': index, **{k: v for k, v in row.items()
                if k not in ('history_sent', 'question')}}, ensure_ascii=False), flush=True)
        report['cases'].append(row)
        (output/'answers.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
finally:
    after = Neo4jStore.state()
    report['graph_after'] = {'generation': after['generation'], 'revision': after['revision']}
    report['graph_generation_revision_unchanged'] = report['graph_before'] == report['graph_after']
    (output/'answers.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    kb.client.close()
    if kb.fallback_client:
        kb.fallback_client.close()
    Neo4jStore.close()
    print(json.dumps({'finished': True, 'output_dir': str(output),
        'graph_unchanged': report['graph_generation_revision_unchanged']}, ensure_ascii=False), flush=True)
