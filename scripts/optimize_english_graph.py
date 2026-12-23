"""Source-preserving, backed-up repairs of the restored English graph."""
import argparse
import copy
import hashlib
import json
import re
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path

from app.config import settings
from app.rag.graph_schema import entity
from app.rag.neo4j_store import Neo4jStore,entity_properties,fact_identity,validate_payload
from app.rag.ontology import semantic_errors
from app.rag.passages import add_missing_passages
from app.rag.loaders import DocumentLoader

ANNOTATIONS=[
 ('benefits/cycle_to_work_scheme.md','Cycle to Work','Benefit','HAS_LIMIT','£2500','Value','The maximum value you can apply for is £2500.'),
 ('guides/hiring/rationale.md','Hiring process','Policy','REQUIRES','Fair and repeatable hiring','Rule','We believe that our hiring process should be fair and repeatable.'),
 ('guides/contributing_to_the_handbook.md','Handbook contribution guide','Information','HAS_PURPOSE','Submit changes without git or a text editor','Activity','This guide aims to make it easier to submit changes'),
 ('guides/line-management/121s.md','One-to-one meetings','Procedure','HAS_PURPOSE','Coaching, mentoring, reflection and growth','Activity',"121's are dedicated time for coaching, mentoring"),
 ('guides/welfare/raising_an_issue.md','Raising an Issue','Policy','HAS_PURPOSE','Raise workplace issues and deal with them swiftly and fairly','Activity','We want everyone in the organisation to be empowered to raise an issue'),
 ('guides/equality-diversity-and-inclusion/policy.md','Diversity and equal opportunities','Policy','HAS_PURPOSE','Identify and address inequalities and barriers','Activity','Equal opportunities and diversity work together by identifying'),
 ('guides/hiring/rationale.md','Hiring process','Policy','REQUIRES','Clearly defined repeatable pipeline','Procedure','In order to achieve fair and repeatable hiring we need to define a process.'),
]


def prepare(snapshot):
    def rows(label):return [copy.deepcopy(n['properties']) for n in snapshot['nodes'] if label in n['labels']]
    payload={'documents':rows('Document'),'chunks':rows('Chunk'),'entities':rows('Entity'),'facts':rows('Fact')}
    payload['sources']=sorted({d['source'] for d in payload['documents']})
    nodes={n['entity_id']:n for n in payload['entities']};changes=[];pending=[];facts=[]
    for f in payload['facts']:
        if f['source_entity_id']==f['target_entity_id']:
            changes.append({'action':'quarantine_reviewed_tautological_self_loop','before':f});continue
        a=nodes[f['source_entity_id']];b=nodes[f['target_entity_id']]
        if (a['kind']=='Role' and f['relation']=='HAS_AMOUNT'
                and (re.search(r'\bSFIA\b',f['target_node']) or re.fullmatch(r'\s*[-*]?\s*Grade\s*:\s*\d+\s*',f['evidence'],re.I))):
            old=copy.deepcopy(f);level=re.search(r'\d+',f['target_node'])
            if level:
                name=('SFIA Level ' if 'SFIA' in f['target_node'] else 'Grade ')+level.group()
                n=entity(name,'Grade');nodes.setdefault(n['id'],entity_properties(n,{}))
                f.update(relation='HAS_GRADE',target_node=n['name'],target_entity_id=n['id'],review_status='reviewed_source')
                f.pop('id',None);f['fact_id']=fact_identity(f);changes.append({'action':'grade_not_amount','before':old,'after':copy.deepcopy(f)})
        errors=semantic_errors(nodes[f['source_entity_id']],f['relation'],nodes[f['target_entity_id']],f['evidence'])
        f['ontology_issues']=errors
        if errors:
            f['review_status']='needs_review';pending.append({'fact_id':f['fact_id'],'issues':errors,'source':f['source_doc'],'evidence':f['evidence']})
        else:f.setdefault('review_status','type_checked')
        f.setdefault('evidence_kind','semantic');facts.append(f)
    payload['facts']=facts
    for index,(source,subject,kind,predicate,target,target_kind,needle) in enumerate(ANNOTATIONS,1):
        matched=False
        for c in payload['chunks']:
            if c['source']!=source or needle not in c['content']:continue
            evidence=next((p.strip() for p in re.split(r'\n\s*\n',c['content']) if needle in p),None)
            if not evidence:continue
            a,b=entity(subject,kind),entity(target,target_kind,c['chunk_id'])
            for n in (a,b):nodes.setdefault(n['id'],entity_properties(n,{}))
            f={k:c.get(k,'') for k in ('document_id','chunk_id','chunk_index','citation','department','version','status','updated_at')}
            f.update(source_doc=source,source_node=a['name'],source_entity_id=a['id'],target_node=b['name'],target_entity_id=b['id'],
                     relation=predicate,evidence=evidence,qualifiers='{}',evidence_kind='semantic',review_status='reviewed_source',
                     annotation_id='english-reviewed-'+str(index))
            f['fact_id']=fact_identity(f);facts.append(f);matched=True
        if not matched:raise ValueError('Reviewed evidence not found: '+source+' '+needle)
    manifest={};by_source={}
    for d in payload['documents']:
        source=d['source'];path=(settings.documents_dir/source).resolve()
        if not path.is_relative_to(settings.documents_dir.resolve()):raise ValueError('Unsafe source')
        digest=hashlib.sha256(path.read_bytes()).hexdigest()
        m=DocumentLoader.metadata_for(source,{source:{'status':'approved','approved_by':'Restored source availability authorized by project owner; not HR sign-off',
             'version':d['version'],'country':'GB','language':'en','organization':'Made Tech',
             'policy_type':'historical_company_handbook','legal_review_status':'not_legally_verified','approval_sha256':digest}})
        manifest[source]=m;by_source[source]=m
        d.update(m,source_sha256=digest,metadata_fingerprint=hashlib.sha256(json.dumps(m,sort_keys=True).encode()).hexdigest())
    for c in payload['chunks']:c.update(by_source[c['source']])
    for f in payload['facts']:
        f.update({k:by_source[f['source_doc']][k] for k in ('country','language','organization','policy_type','legal_review_status')})
    payload['entities']=list(nodes.values())
    added=add_missing_passages(payload)
    payload['facts']=list({fact_identity(f):f for f in payload['facts']}.values())
    used={f[k] for f in payload['facts'] for k in ('source_entity_id','target_entity_id')}
    payload['entities']=[n for n in payload['entities'] if n['entity_id'] in used]
    validate_payload(payload,check_ontology=False)
    return payload,manifest,changes,pending,added


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--apply',action='store_true');args=parser.parse_args()
    out=settings.data_dir/'graph_optimization/optimization_20261025';out.mkdir(parents=True,exist_ok=True)
    snapshot=Neo4jStore.export();state=next(n['properties'] for n in snapshot['nodes'] if 'GraphState' in n['labels'])
    if any(n['properties'].get('annotation_id','').startswith('english-reviewed-') for n in snapshot['nodes']):
        raise ValueError('English optimization already applied; use maintenance tools for subsequent edits')
    payload,manifest,changes,pending,added=prepare(snapshot)
    for name,value in [('graph_changes.json',changes),('pending_semantic_review.json',pending)]:
        (out/name).write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
    result={'applied':False,'facts':len(payload['facts']),'reviewed_changes':dict(Counter(c['action'] for c in changes)),
            'reviewed_annotation_specs':len(ANNOTATIONS),'pending_semantic_review':len(pending),
            'document_passages_added':added,'documents':len(manifest)}
    if args.apply:
        archive=settings.data_dir/'backups'/('before_english_optimization_'+datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S'))
        archive.mkdir(parents=True)
        (archive/'graph.json').write_text(json.dumps(snapshot,ensure_ascii=False),encoding='utf-8')
        path=settings.documents_dir/'metadata.json';old=path.read_bytes() if path.exists() else None
        if old:(archive/'metadata.json').write_bytes(old)
        (archive/'source_hashes.json').write_text(json.dumps({s:m['approval_sha256'] for s,m in manifest.items()},indent=2),encoding='utf-8')
        from app.rag.ingestion import write_json
        write_json(path,manifest)
        try:publication=Neo4jStore.publish(payload,expected_generation=state['generation'],validate_ontology=False)
        except Exception:
            if old is None:path.unlink()
            else:path.write_bytes(old)
            raise
        result.update(applied=True,backup=str(archive),publication=publication)
    (out/'publication.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':
    try:main()
    finally:Neo4jStore.close()
