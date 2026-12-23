"""Mechanical diagnostics plus pinned, explicit semantic decisions. No auto-pass."""
import hashlib
import json
from pathlib import Path

from scripts.evaluation_common import extract_citation_ids

ROOT=Path(__file__).resolve().parents[1]
FIXTURES=('graph_retrieval_gold.json','graph_retrieval_holdout.json','graph_optimization_holdout.json','extended_benchmark.json')


def digest(value):
    return hashlib.sha256(value).hexdigest()


def load_gold():
    gold={};hashes={}
    for name in FIXTURES:
        p=ROOT/'tests/fixtures'/name
        if not p.exists():continue
        hashes[name]=digest(p.read_bytes())
        for case in json.loads(p.read_text(encoding='utf-8-sig')):
            if case['id'] in gold:raise ValueError('Duplicate gold case: '+case['id'])
            gold[case['id']]=case
    return gold,hashes


def precheck(case,gold):
    response=case['answer'];text=response.get('answer','');sources=response.get('sources',[])
    ids=extract_citation_ids(text);kind=case.get('kind',gold.get('kind'))
    valid=bool(ids) and all(1<=i<=len(sources) for i in ids)
    if not sources and not ids and kind=='unsupported':valid=True
    return {'id':case['id'],'kind':kind,'topic':gold.get('topic',''),'question':gold.get('question',''),
      'answer_mode':response.get('retrieval',{}).get('answer_mode','unknown'),
      'citations_valid':valid,'citation_ids':ids,
      'runtime_checks':response.get('retrieval',{}).get('answer_checks',[]),
      'review_status':'pending','answer_correct':None,'conditions_preserved':None,
      'refusal_correct':None,'critical_error':None,'scope_ok':None,
      'note':'Mechanical diagnostics only; fallback/keyword matches do not establish semantic correctness.'}


def review_binding(raw_path,gold,fixture_hashes,cases):
    sources={}
    for case in cases:
        if case['id'] not in gold:raise ValueError('Gold is missing: '+case['id'])
        source=gold[case['id']].get('document')
        if source:
            path=(ROOT/'data/documents'/source).resolve()
            if not path.is_relative_to((ROOT/'data/documents').resolve()):raise ValueError('Unsafe source')
            sources[source]=digest(path.read_bytes())
    return {'raw_answers_sha256':digest(raw_path.read_bytes()),'fixture_sha256':fixture_hashes,'source_sha256':sources}


def build_report(raw_path,decisions_path=None):
    raw_path=Path(raw_path);raw=json.loads(raw_path.read_text(encoding='utf-8-sig'))
    cases=raw['cases'];gold,hashes=load_gold()
    if len({c['id'] for c in cases})!=len(cases):raise ValueError('Duplicate answer case IDs')
    binding=review_binding(raw_path,gold,hashes,cases)
    decisions={};reviewer=None
    if decisions_path:
        value=json.loads(Path(decisions_path).read_text(encoding='utf-8'))
        if value.get('binding')!=binding:raise ValueError('Review inputs changed; stale decisions rejected')
        reviewer=value.get('reviewer')
        if not isinstance(reviewer,str) or not reviewer.strip():raise ValueError('Named reviewer required')
        for decision in value['decisions']:
            identity=decision['id']
            if identity in decisions or identity not in {c['id'] for c in cases}:raise ValueError('Unknown/duplicate review ID')
            if decision.get('verdict') not in {'pass','partial','fail'}:raise ValueError('Invalid verdict')
            if not isinstance(decision.get('reason'),str) or len(decision['reason'].strip())<20:raise ValueError('Substantive review reason required')
            for key in ('conditions_preserved','citation_supported','critical_error','scope_ok'):
                if type(decision.get(key)) is not bool:raise ValueError('Typed review outcome required: '+key)
            if decision['verdict']=='pass' and (decision['critical_error'] or not decision['conditions_preserved'] or not decision['citation_supported'] or not decision['scope_ok']):
                raise ValueError('Pass conflicts with failed conditions/citations or critical error')
            reviewed_case=next(c for c in cases if c['id']==identity)
            if reviewed_case.get('kind',gold[identity].get('kind'))=='unsupported':
                if type(decision.get('refusal_correct')) is not bool:raise ValueError('Explicit refusal review required')
                if decision['verdict']=='pass' and not decision['refusal_correct']:raise ValueError('Cannot pass incorrect refusal')
            decisions[identity]=decision
    rows=[]
    for case in cases:
        row=precheck(case,gold[case['id']]);d=decisions.get(case['id'])
        if d:
            if d['verdict']=='pass' and not row['citations_valid']:raise ValueError('Cannot pass invalid citations')
            row.update(review_status='reviewed',verdict=d['verdict'],answer_correct=d['verdict']=='pass',
                       conditions_preserved=d['conditions_preserved'],critical_error=d['critical_error'],
                       citation_supported=d['citation_supported'],scope_ok=d['scope_ok'],
                       refusal_correct=d.get('refusal_correct'),note=d['reason'],reviewer=reviewer)
        rows.append(row)
    reviewed=[r for r in rows if r['review_status']=='reviewed'];passed=sum(r['answer_correct'] for r in reviewed)
    return {'status':'review_complete' if len(reviewed)==len(rows) else 'manual_review_pending',
      'method':'Pinned direct semantic decisions; automatic precheck never awards correctness',
      'binding':binding,'collection_graph':raw.get('graph_sha256'),'collection_runtime':raw.get('runtime_sha256'),
      'applies_to_current_production':'not_certified; collected historical responses only',
      'metrics':{'cases':len(rows),'reviewed':len(reviewed),'pending':len(rows)-len(reviewed),
                 'passed_reviewed':passed,'accuracy_of_reviewed_pct':100*passed/len(reviewed) if reviewed else None,
                 'system_accuracy_pct':None,'mechanically_valid_citations':sum(r['citations_valid'] for r in rows)},
      'details':rows}


def cli():
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--answers',type=Path,default=ROOT/'data/graph_optimization/all_60_answers_for_review.json')
    parser.add_argument('--decisions',type=Path)
    parser.add_argument('--output',type=Path,default=ROOT/'data/graph_optimization/answer_review_report.json')
    args=parser.parse_args();report=build_report(args.answers,args.decisions)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'status':report['status'],'metrics':report['metrics']},ensure_ascii=False))
