"""Live read-only service A/B collection; never schema setup or ingestion."""
import argparse
import gzip
import hashlib
import json
import logging
import sys
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from openai import OpenAI
from app.config import settings
from app.rag.service import HRKnowledgeBase
from app.rag.neo4j_store import Neo4jStore
from app.rag.graph_search import GraphSearch
from app.rag.multihop import MultiHopCoordinator
from app.rag.retrieval_plan import Requirement, RetrievalPlan
from app.rag.evidence_selection import build_multihop_context
from app.rag.conversation import contextual_query


CASES = [
    ('work_ready', 'Work Ready có ngân sách bao nhiêu?', []),
    ('holiday', 'Mỗi năm nhân viên có bao nhiêu ngày nghỉ phép và đã gồm ngày lễ chưa?', []),
    ('loan_limit', 'Season Ticket Loan có hạn mức tối đa bao nhiêu?', []),
    ('cycle_limit', 'Cycle to Work có hạn mức bao nhiêu và trả qua lương trong bao lâu?', []),
    ('pension', 'Mức đóng hưu trí tối thiểu của công ty là bao nhiêu?', []),
    ('work_ready_conditions', 'Work Ready dùng để mua gì và cần hoàn thành đào tạo nào trước khi sử dụng?', []),
    ('loan_approval', 'Tôi đang thử việc có được Season Ticket Loan không và ai phê duyệt khoản vay?', []),
    ('two_budgets', 'Work Ready và Cycle to Work có hạn mức bao nhiêu?', []),
    ('loan_exit', 'Nếu nghỉ việc trước khi trả hết Season Ticket Loan thì khoản còn lại xử lý thế nào?', []),
    ('holiday_carry', 'Có được chuyển ngày nghỉ phép sang năm sau hoặc mua thêm ngày nghỉ không?', []),
    ('tech_approval', 'Ai xét duyệt đơn TechScheme và đơn được xét vào lúc nào?', []),
    ('rent_unknown', 'Tài liệu có quy định công ty hỗ trợ tiền thuê nhà cho nhân viên không?', []),
    ('leave_ambiguous', 'Nếu nghỉ trên 2 tuần thì nhân viên phải báo trước bao lâu?', []),
    ('leave_followup', 'Nếu nghỉ trên 2 tuần thì phải báo trước bao lâu?', [
        {'role': 'user', 'content': 'Tôi muốn hỏi về chính sách nghỉ phép năm.'}]),
    ('parental', 'Nghỉ thai sản và nghỉ dành cho người cha được trả đủ lương bao lâu, cần điều kiện gì?', []),
]


def snapshot(path):
    export = Neo4jStore.export()
    for n in export['nodes']:
        n['labels'] = sorted(n['labels'])
    for key in ('nodes', 'relationships'):
        export[key].sort(key=lambda item: json.dumps(item, sort_keys=True, ensure_ascii=False, default=str))
    raw = json.dumps(export, sort_keys=True, ensure_ascii=False, default=str, separators=(',', ':')).encode('utf-8')
    path.write_bytes(gzip.compress(raw))
    return {'sha256': hashlib.sha256(raw).hexdigest(), 'nodes': len(export['nodes']),
            'relationships': len(export['relationships'])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--answers', action='store_true')
    parser.add_argument('--resume-from', type=Path)
    parser.add_argument('--case-id', action='append', default=[])
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    sys.stdout.reconfigure(encoding='utf-8')
    # Host override applies to this process only. Keep credentials in settings.
    settings.neo4j_uri = 'bolt://127.0.0.1:7688'
    flags = settings.multihop_enabled, settings.graph_bfs_enabled
    report = {'evaluation': 'live_service_AB' if args.answers else 'live_retrieval_component_AB',
              'calls': [], 'started': datetime.now(timezone(timedelta(hours=7))).isoformat()}
    already_ok = set()
    if args.resume_from:
        previous = json.loads(args.resume_from.read_text(encoding='utf-8'))
        already_ok = {(r['id'], r['bfs_enabled']) for r in previous['calls'] if r['status'] == 'ok'}
        report['resumed_from'] = str(args.resume_from)
        report['previous_successes'] = len(already_ok)
    report['graph_before'] = snapshot(args.output/'graph_before.json.gz')
    report['state_before'] = Neo4jStore.state()
    kb = HRKnowledgeBase.__new__(HRKnowledgeBase)  # Bypass write-capable ensure_schema.
    kb.client = kb.fallback_client = None
    if args.answers:
        kb.client = OpenAI(base_url=settings.llm_base_url, api_key=settings.api_key,
                           timeout=settings.llm_request_timeout, max_retries=0)
        if settings.llm_fallback_base_url:
            kb.fallback_client = OpenAI(base_url=settings.llm_fallback_base_url,
                api_key=settings.llm_fallback_api_key, timeout=settings.llm_request_timeout, max_retries=0)
    failures = 0
    cases = [c for c in CASES if not args.case_id or c[0] in args.case_id]
    try:
        for index, (case_id, question, history) in enumerate(cases):
            for enabled in ((False, True) if index % 2 == 0 else (True, False)):
                if (case_id, enabled) in already_ok:
                    continue
                settings.multihop_enabled = True
                settings.graph_bfs_enabled = enabled
                row = {'id': case_id, 'bfs_enabled': enabled, 'question': question, 'history': history}
                start = time.monotonic()
                try:
                    if args.answers:
                        result = kb.answer(question, history)
                    else:
                        query = contextual_query(question, history)
                        coordinator = MultiHopCoordinator(search_fn=GraphSearch.search,
                            state_fn=Neo4jStore.state, bfs_enabled=enabled,
                            adjacency_fn=GraphSearch.get_entity_adjacency, seed_fn=GraphSearch.get_seed_entities)
                        plan = RetrievalPlan('direct', [Requirement('question', query)])
                        retrieval = coordinator.execute(plan)
                        context, _, selected = build_multihop_context(retrieval.facts_by_requirement,
                            plan.requirements, retrieval.registry)
                        result = {'context': context, 'trace': retrieval.trace,
                                  'sources': retrieval.registry.to_sources(), 'contextualized_query': query}
                    row.update(status='ok', result=result)
                    failures = 0
                except Exception as exc:
                    row.update(status='error', error_type=type(exc).__name__,
                               error_code=getattr(exc, 'code', None),
                               http_status=getattr(exc, 'status_code', getattr(exc, 'status', None)),
                               provider_status=getattr(exc, 'provider_status', None),
                               retry_after=getattr(exc, 'retry_after', None))
                    failures += 1
                row['elapsed_ms'] = round((time.monotonic()-start)*1000, 2)
                report['calls'].append(row)
                (args.output/'results.json').write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding='utf-8')
                print(json.dumps({'case': case_id, 'bfs': enabled, 'status': row['status'],
                                  'elapsed_ms': row['elapsed_ms'], 'error_type': row.get('error_type')}, ensure_ascii=False), flush=True)
                if failures >= (1 if args.resume_from else 3):
                    report['stopped'] = 'provider_unavailable_on_resume' if args.resume_from else 'three_consecutive_errors'
                    return
    finally:
        settings.multihop_enabled, settings.graph_bfs_enabled = flags
        report['graph_after'] = snapshot(args.output/'graph_after.json.gz')
        report['graph_unchanged'] = report['graph_before'] == report['graph_after']
        report['state_after'] = Neo4jStore.state()
        report['completed_calls'] = len(report['calls'])
        report['expected_calls'] = len(cases)*2
        report['combined_successes'] = len(already_ok | {
            (r['id'], r['bfs_enabled']) for r in report['calls'] if r['status'] == 'ok'})
        (args.output/'results.json').write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding='utf-8')
        if kb.client:
            kb.client.close()
        if kb.fallback_client:
            kb.fallback_client.close()
        Neo4jStore.close()
        print(json.dumps({'finished': True, 'completed': report['completed_calls'],
                          'graph_unchanged': report['graph_unchanged']}), flush=True)


if __name__ == '__main__':
    main()
