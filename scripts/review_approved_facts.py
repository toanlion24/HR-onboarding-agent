"""Read-only review queue for mechanically approved semantic facts. Never publishes."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from app.config import settings
from app.rag.neo4j_store import Neo4jStore
from app.rag.ontology import semantic_errors


def row_hash(row):
    return hashlib.sha256(json.dumps(row,ensure_ascii=False,sort_keys=True).encode()).hexdigest()


def audit():
    before=Neo4jStore.fingerprint();state=Neo4jStore.state()
    rows=Neo4jStore.query('''MATCH (a:Entity {scope:$scope})-[:SUBJECT_OF]->
        (f:Fact {scope:$scope})-[:OBJECT]->(b:Entity {scope:$scope})
        MATCH (c:Chunk {scope:$scope})-[:SUPPORTS]->(f)
        WHERE f.review_status IN ['approved','needs_review']
        RETURN properties(f) AS fact,a.name AS subject,a.kind AS subject_kind,
               b.name AS object,b.kind AS object_kind,c.content AS source_context''')
    queue=[]
    for row in rows:
        f=row['fact'];e=f['evidence'].casefold();flags=[]
        errors=semantic_errors({'name':row['subject'],'kind':row['subject_kind']},f['relation'],
                              {'name':row['object'],'kind':row['object_kind']},f['evidence'])
        if errors:flags.extend(errors)
        if f['relation']=='MANAGED_BY' and any(p in e for p in ('take part','participat','own work','work of others')):
            flags.append('management_actor_or_direction_requires_review')
        if row['object_kind']=='Role' and row['object'].casefold() in {'own work','work of others','this role','you'}:
            flags.append('role_is_not_resolved_actor')
        if f.get('ontology_issues') and not errors:flags.append('historical_guard_flags_not_reconciled')
        queue.append({'fact_id':f['fact_id'],'binding_sha256':row_hash(row),'priority':'high' if any(x!='historical_guard_flags_not_reconciled' for x in flags) else 'normal',
                      'flags':flags,'source_doc':f['source_doc'],'subject':row['subject'],'subject_kind':row['subject_kind'],
                      'predicate':f['relation'],'object':row['object'],'object_kind':row['object_kind'],
                      'evidence':f['evidence'],'source_context':row['source_context'],
                      'semantic_verdict':None,'proposed_action':None,'reason':None})
    queue.sort(key=lambda r:(r['priority']!='high',r['source_doc'],r['fact_id']))
    if before!=Neo4jStore.fingerprint():raise ValueError('Graph changed during audit; rerun')
    return {'mode':'read_only_draft','scope':settings.neo4j_scope,'graph_fingerprint':before,
            'generation':state['generation'],'revision':state['revision'],'graph_unchanged':True,
            'summary':{'cases':len(queue),'priorities':dict(Counter(r['priority'] for r in queue)),
                       'semantic_approved_by_this_tool':0},'cases':queue}


def cli():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=settings.data_dir/'graph_optimization/approved_facts_review.json')
    args=parser.parse_args();report=audit()
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report['summary']))


if __name__=='__main__':
    try:cli()
    finally:Neo4jStore.close()
