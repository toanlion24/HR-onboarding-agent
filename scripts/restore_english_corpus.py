"""Restore the pre-localization English files and graph; archive the active VN copy."""
import argparse
import copy
import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

from app.config import settings
from app.rag.neo4j_store import Neo4jStore, validate_payload

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'data/backups/vietnam_localization_20261022/documents'
SNAPSHOT=ROOT/'data/backups/neo4j_20261022_110325_297486.json'


def file_hashes(folder):
    return {p.relative_to(folder).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
            for p in folder.rglob('*') if p.is_file()}


def prepare(snapshot):
    if snapshot['scope']!=settings.neo4j_scope:raise ValueError('Backup scope does not match active scope')
    def rows(kind):return [copy.deepcopy(n['properties']) for n in snapshot['nodes'] if kind in n['labels']]
    docs=rows('Document')
    p={'sources':sorted({d['source'] for d in docs}),'documents':docs,'chunks':rows('Chunk'),
       'entities':rows('Entity'),'facts':rows('Fact')}
    old_ids=[f['fact_id'] for f in p['facts']]
    validate_payload(p,check_ontology=False)
    if old_ids!=[f['fact_id'] for f in p['facts']]:raise ValueError('Backup fact identities changed during validation')
    if [len(p[k]) for k in ('documents','chunks','entities','facts')]!=[173,1532,6431,6728]:
        raise ValueError('Unexpected backup counts')
    for d in docs:
        path=(SOURCE/d['source']).resolve()
        if not path.is_relative_to(SOURCE.resolve()) or not path.is_file():
            raise ValueError('Missing or unsafe source file: '+d['source'])
    return p


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--apply',action='store_true');args=parser.parse_args()
    snapshot=json.loads(SNAPSHOT.read_text(encoding='utf-8'));payload=prepare(snapshot)
    summary={'applied':False,'source_files':len(file_hashes(SOURCE)),
             **{k:len(payload[k]) for k in ('documents','chunks','entities','facts')},
             'historical_ontology_preserved':True,'provenance_validation_passed':True}
    if not args.apply:print(json.dumps(summary));return
    active=settings.documents_dir.resolve();expected=(ROOT/'data/documents').resolve()
    if active!=expected:raise ValueError('Unexpected active document directory')
    stamp=datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f')
    archive=(ROOT/'data/backups'/('before_english_restore_'+stamp)).resolve()
    if not archive.is_relative_to((ROOT/'data/backups').resolve()):raise ValueError('Unsafe archive path')
    archive.mkdir(parents=True)
    staged=archive/'staged_english_documents';shutil.copytree(SOURCE,staged)
    if file_hashes(staged)!=file_hashes(SOURCE):raise ValueError('Staged source hashes differ')
    cross=Neo4jStore.query('''MATCH (n:HRGraphV2 {scope:$scope})-[r]-(m)
        WHERE m.scope IS NULL OR m.scope<>$scope RETURN count(r) AS count''')[0]['count']
    if cross:raise ValueError('Unexpected cross-scope relationships')
    current=Neo4jStore.export()
    state=next(n['properties'] for n in current['nodes'] if 'GraphState' in n['labels'])
    (archive/'graph_before_restore.json').write_text(json.dumps(current,ensure_ascii=False),encoding='utf-8')
    vn=archive/'vietnamese_documents'
    active.rename(vn);staged.rename(active)
    try:
        result=Neo4jStore.publish(payload,reset=True,expected_generation=state['generation'],validate_ontology=False)
    except Exception:
        active.rename(archive/'failed_english_documents');vn.rename(active)
        raise
    # Remove the old translation staging area from the working data tree as well.
    old_stage=(ROOT/'data/localization_vi').resolve()
    if old_stage.exists() and old_stage.parent==(ROOT/'data').resolve():
        old_stage.rename(archive/'vietnamese_staging')
    restored=Neo4jStore.export()
    for kind in ('Document','Chunk','Entity','Fact'):
        key={'Document':'documents','Chunk':'chunks','Entity':'entities','Fact':'facts'}[kind]
        actual=[n['properties'] for n in restored['nodes'] if kind in n['labels']]
        ident={'Document':'document_id','Chunk':'chunk_id','Entity':'entity_id','Fact':'fact_id'}[kind]
        if sorted(actual,key=lambda n:n[ident])!=sorted(payload[key],key=lambda n:n[ident]):
            raise ValueError('Restored graph properties differ: '+kind)
    if file_hashes(active)!=file_hashes(SOURCE):raise ValueError('Active source hashes differ')
    summary.update(applied=True,publication=result,archive=str(archive),
       graph_snapshot=str(SNAPSHOT),source_directory=str(SOURCE),files_exact_match=True,
       graph_properties_exact_match=True,relationships=len(restored['relationships']),
       fingerprint=Neo4jStore.fingerprint())
    (ROOT/'data/english_restoration.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    (archive/'restoration.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(summary,ensure_ascii=False),flush=True)


if __name__=='__main__':
    try:main()
    finally:Neo4jStore.close()
