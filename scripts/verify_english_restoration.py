"""Verify live nodes, physical relationships and source files against the English backup."""
import json
from collections import Counter
from pathlib import Path

from app.rag.neo4j_store import Neo4jStore
from app.config import settings
from scripts.restore_english_corpus import ROOT, SOURCE, SNAPSHOT, file_hashes


def canonical(snapshot):
    identities={};nodes=[]
    for n in snapshot['nodes']:
        if 'GraphState' in n['labels']:continue
        p=n['properties']
        kind=next(k for k in ('Document','Chunk','Entity','Fact') if k in n['labels'])
        field={'Document':'document_id','Chunk':'chunk_id','Entity':'entity_id','Fact':'fact_id'}[kind]
        identity=(kind,p[field],p.get('version','') if kind=='Document' else '')
        identities[n['id']]=identity
        nodes.append(json.dumps({'identity':identity,'labels':sorted(n['labels']),'properties':p},sort_keys=True,ensure_ascii=False))
    edges=Counter(json.dumps([identities[r['source']],r['type'],identities[r['target']],r['properties']],sort_keys=True,ensure_ascii=False)
                  for r in snapshot['relationships'])
    return Counter(nodes),edges


def run():
    before=Neo4jStore.fingerprint();actual=Neo4jStore.export()
    expected=json.loads(SNAPSHOT.read_text(encoding='utf-8'))
    a,b=canonical(actual),canonical(expected)
    properties=[n['properties'] for n in actual['nodes']]
    checks={'all_183_source_files_byte_identical':file_hashes(settings.documents_dir)==file_hashes(SOURCE),
            'all_historical_node_properties_restored':a[0]==b[0],
            'all_21716_relationships_restored':a[1]==b[1],
            'no_active_vi_version_or_language':not any(p.get('language')=='vi' or str(p.get('version','')).startswith('vi-') for p in properties),
            'no_vietnam_rule_annotations':not any(p.get('annotation_id','').startswith('vn-hr-reviewed-') for p in properties),
            'no_active_translation_staging':not (ROOT/'data/localization_vi').exists(),
            'verification_did_not_change_graph':before==Neo4jStore.fingerprint()}
    report={'graph_fingerprint':before,'checks':checks,'all_passed':all(checks.values()),
            'nodes_excluding_graphstate':sum(a[0].values()),'physical_relationships':sum(a[1].values())}
    out=ROOT/'data/graph_optimization/english_restoration_20261025';out.mkdir(parents=True,exist_ok=True)
    (out/'acceptance.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False))
    if not report['all_passed']:raise AssertionError([k for k,v in checks.items() if not v])


if __name__=='__main__':
    try:run()
    finally:Neo4jStore.close()
