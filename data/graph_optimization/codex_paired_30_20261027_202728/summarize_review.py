"""Summarize explicit Codex decisions; does not automatically judge semantics."""
import json
import math
import re
from collections import Counter
from pathlib import Path
from statistics import mean, median

HERE = Path(__file__).resolve().parent
data = json.loads((HERE/'answers.json').read_text(encoding='utf-8'))
decisions = json.loads((HERE/'codex_decisions.json').read_text(encoding='utf-8'))['rows']
cases = {c['id']: c for c in json.loads((HERE/'cases_frozen.json').read_text(encoding='utf-8'))}
assert data['status'] == 'collection_complete', data['status']
assert len(decisions) == 30 and len({r['id'] for r in decisions}) == 30
by_id = {r['id']: r for r in decisions}
summary = {'reviewer':'Codex; not independent HR expert or human validation',
    'rubric':'review_rubric.md', 'case_count':30, 'service_calls':len(data['results']),
    'graph_full_snapshot_unchanged':data['graph_full_snapshot_unchanged'],
    'files_unchanged':data['files_unchanged'], 'modes':{}, 'changes':[]}
review_rows = []
for mode in ('baseline','candidate'):
    rows = [r for r in data['results'] if r['mode'] == mode]
    counts = Counter(by_id[r['id']][mode] for r in rows)
    seconds = sorted(r['elapsed_seconds'] for r in rows)
    categories = {}
    for category in sorted({r['category'] for r in rows}):
        cat = [r for r in rows if r['category'] == category]
        categories[category] = {'total':len(cat), 'verdicts':dict(Counter(by_id[r['id']][mode] for r in cat))}
    plans = Counter(r.get('response',{}).get('retrieval',{}).get('multihop_trace',{}).get('plan_mode','legacy_or_routing') for r in rows)
    deps = [r['id'] for r in rows if any(req.get('depends_on') for req in
        r.get('response',{}).get('retrieval',{}).get('multihop_trace',{}).get('requirements',[]))]
    summary['modes'][mode] = {'verdicts':dict(counts), 'pass_rate_percent':round(100*counts['PASS']/len(rows),2),
        'api_exceptions':sum(r['status']=='error' for r in rows),
        'mean_seconds':round(mean(seconds),3), 'median_seconds':round(median(seconds),3),
        'p95_seconds_nearest_rank':seconds[math.ceil(.95*len(seconds))-1],
        'categories':categories,'plan_modes':dict(plans),'dependency_case_ids':deps,
        'fallbacks':dict(Counter(r.get('response',{}).get('retrieval',{}).get('answer_mode','routing_or_no_context') for r in rows))}
    for row in rows:
        response = row.get('response',{})
        trace = response.get('retrieval',{})
        refs = [int(n) for match in re.findall(r'\[(\d+(?:\s*,\s*\d+)*)\]',response.get('answer','')) for n in match.split(',')]
        sources = response.get('sources',[])
        included = trace.get('answer_trace',{}).get('context',{}).get('included_citation_ids')
        review_rows.append({'id':row['id'],'mode':mode,'question':row['question'],
            'answer':response.get('answer'), 'verdict':by_id[row['id']][mode],
            'rationale':by_id[row['id']]['reason'],'stage':by_id[row['id']]['stage'],
            'reference_documents':by_id[row['id']]['evidence'],
            'citation_ids':refs, 'citation_ids_in_sources':all(1<=i<=len(sources) for i in refs),
            'citation_ids_in_context':None if included is None else all(i in included for i in refs),
            'cited_evidence':[{'citation_id':i,'source':sources[i-1].get('source'),
                'evidence':sources[i-1].get('evidence')} for i in sorted(set(refs)) if 1<=i<=len(sources)],
            'semantic_review_method':'Codex reading, not lexical matching or an extra model API call',
            'expected_claims_not_used_as_unquestioned_truth':cases[row['id']]['expected_claims']})

scores = {'FAIL':0,'PARTIAL':1,'PASS':2}
for row in decisions:
    if row['baseline'] != row['candidate']:
        summary['changes'].append({'id':row['id'],'baseline':row['baseline'], 'candidate':row['candidate'],
            'direction':'improved' if scores[row['candidate']]>scores[row['baseline']] else 'regressed'})

gateway = []
for line in (HERE/'gateway.log').read_text(encoding='utf-8').splitlines():
    if ' {' in line:
        prefix,payload=line.split(' ',1)
        try:
            gateway.append((prefix,json.loads(payload)))
        except ValueError:
            pass
selected = [v for k,v in gateway if k=='llm_provider_selected']
summary['gateway'] = {'logical_completions_succeeded':len(selected),
    'selected_provider_counts':dict(Counter(v.get('provider') for v in selected)),
    'failed_attempt_events':sum(k=='llm_attempt_failed' for k,v in gateway),
    'usage_tokens_available':False,
    'note':'Gateway log counts model completions including planners/resolvers; service calls are not API-call counts.'}
summary['citation_shape_audit'] = {
    'rows_with_invalid_source_ids':[{'id':r['id'],'mode':r['mode']} for r in review_rows if not r['citation_ids_in_sources']],
    'rows_with_out_of_context_ids':[{'id':r['id'],'mode':r['mode']} for r in review_rows if r['citation_ids_in_context'] is False],
    'note':'Shape validity does not prove claim support; see rationale and cited_evidence.'}
(HERE/'codex_review_60.json').write_text(json.dumps(review_rows,ensure_ascii=False,indent=2),encoding='utf-8')
(HERE/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(summary,ensure_ascii=True,indent=2))
