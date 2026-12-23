"""Content-addressed extraction and serialized, recoverable staged uploads."""
import hashlib
import json
import logging
import shutil
from pathlib import Path
from threading import RLock
from uuid import uuid4

from ..config import settings
from .graph_schema import stable_id
from .loaders import DocumentLoader
from .neo4j_store import Neo4jStore, prepare_payload
from .prompts import EXTRACTION_PROMPT, SUPPORTED_EXTENSIONS
from .retrievers import GraphExtractionError, GraphRetriever

INGEST_LOCK=RLock()
JSON_LOCK=RLock()
logger = logging.getLogger(__name__)


def extraction_validation_feedback(exc):
    cause = exc.__cause__
    if isinstance(cause, ValueError):
        message = str(cause)
        if message.startswith('Ontology violation:'):
            return message
        if message.startswith(('Unsupported relation:', 'Unsupported entity type:')):
            return 'Use only the relation and entity labels listed in the extraction schema.'
    return None


def write_json(path, value):
    with JSON_LOCK:
        path.parent.mkdir(parents=True,exist_ok=True)
        temp=path.with_name(path.name+'.'+uuid4().hex+'.tmp')
        temp.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
        temp.replace(path)


def read_json(path):
    with JSON_LOCK:return json.loads(path.read_text(encoding='utf-8'))


def extract_cached(client, document, source):
    schema=Path(__file__).with_name('graph_schema.py').read_text(encoding='utf-8')
    guard=Path(__file__).with_name('ontology.py').read_text(encoding='utf-8')
    cache=settings.data_dir/'graph_ingest_cache';cache.mkdir(parents=True,exist_ok=True)
    facts=[]
    for index,chunk in enumerate(document.chunks):
        key=stable_id('extraction-v3',schema,guard,EXTRACTION_PROMPT,settings.llm_model,
            settings.llm_base_url,source,str(index),chunk.content,chunk.citation,
            json.dumps(document.metadata,sort_keys=True))
        path=cache/(key+'.json')
        if path.exists():batch=json.loads(path.read_text(encoding='utf-8'))
        else:
            try:
                batch=GraphRetriever.extract(client,[chunk],source,document.metadata,chunk_offset=index)
            except GraphExtractionError as exc:
                violation = extraction_validation_feedback(exc)
                if not violation:
                    raise
                try:
                    batch = GraphRetriever.extract(
                        client, [chunk], source, document.metadata, chunk_offset=index,
                        validation_feedback=(
                            f'{violation}. Recheck the entity types for each relation. '
                            'Omit any fact that cannot be represented by the schema without changing its meaning.'
                        ),
                    )
                except GraphExtractionError as retry_error:
                    if not extraction_validation_feedback(retry_error):
                        raise
                    # Payload preparation indexes unsupported chunks as verbatim passages.
                    logger.warning('Using source passage after schema rejection: document=%s chunk=%d',
                                   source, index + 1)
                    continue
            write_json(path,batch)
        facts.extend(batch)
    return facts


def stage_upload(filename, content):
    name=Path(filename or '').name
    if not name or name in {'.','..'} or '/' in name or '\\' in name:
        raise ValueError('Invalid file name')
    if Path(name).suffix.lower() not in SUPPORTED_EXTENSIONS:raise ValueError('Unsupported file type')
    if not content or len(content)>20*1024*1024:raise ValueError('File must contain 1 byte to 20 MB')
    folder=settings.data_dir/'pending_uploads'/uuid4().hex;folder.mkdir(parents=True)
    path=folder/name;path.write_bytes(content)
    digest=hashlib.sha256(content).hexdigest()
    metadata={'version':'upload-'+digest[:16],'status':'draft','approved_by':''}
    doc=DocumentLoader.load_document(path,{name:metadata},relative_source=name)
    if not doc.chunks:raise ValueError('No readable text')
    package={'source':name,'path':str(path.resolve()),'sha256':digest,'metadata':doc.metadata,
             'title':doc.title,'file_type':doc.file_type,'chunks':[vars(c) for c in doc.chunks]}
    write_json(folder/'package.json',package)
    return {'package':str((folder/'package.json').resolve()),'filename':name,'chunks':len(doc.chunks),
            'preview':'\n\n'.join(c.content for c in doc.chunks)[:5000],'status':'awaiting_approval'}


def _restore_files(journal):
    target=Path(journal['target']);backup=Path(journal['backup'])
    if journal['had_file']:shutil.copyfile(backup,target)
    elif target.exists():target.unlink()
    manifest=Path(journal['manifest'])
    if journal['old_manifest'] is None:
        if manifest.exists():manifest.unlink()
    else:write_json(manifest,journal['old_manifest'])


def recover_uploads():
    """Resolve crash windows by checking the committed source digest in Neo4j."""
    with INGEST_LOCK:
        for path in (settings.data_dir/'pending_uploads').glob('*/journal.json'):
            journal=json.loads(path.read_text(encoding='utf-8'))
            if journal['phase']!='installing':continue
            target=Path(journal['target']).resolve()
            if target.parent!=settings.documents_dir.resolve():raise ValueError('Unsafe recovery target')
            rows=Neo4jStore.query('''MATCH (d:Document {scope:$scope,source:$source,version:$version})
                RETURN d.source_sha256 AS digest,d.metadata_fingerprint AS fingerprint''',source=journal['source'],version=journal['version'])
            if not any(r['digest']==journal['sha256'] and r['fingerprint']==journal.get('metadata_fingerprint') for r in rows):
                _restore_files(journal);journal['phase']='rolled_back'
            else:journal['phase']='committed'
            write_json(path,journal)

        # Check if active graph generation matches semantic index
        try:
            st = Neo4jStore.state()
            if st and st.get('ready') and st.get('generation'):
                from .semantic_index import IndexRegistry
                pointer = IndexRegistry.get_current_pointer(settings.neo4j_scope)
                if not pointer or pointer.get('generation') != st['generation']:
                    from scripts.build_semantic_graph_index import build_semantic_index
                    build_semantic_index(scope=settings.neo4j_scope)
        except Exception:
            pass


def approve_upload(kb, package_path, reviewer, organization='', country='', language=''):
    with INGEST_LOCK:
        package_path=Path(package_path).resolve()
        if not package_path.is_relative_to((settings.data_dir/'pending_uploads').resolve()):raise ValueError('Invalid package')
        package=json.loads(package_path.read_text(encoding='utf-8'))
        path=Path(package['path'])
        if path.parent!=package_path.parent or hashlib.sha256(path.read_bytes()).hexdigest()!=package['sha256']:
            raise ValueError('Uploaded content changed; review it again')
        if not reviewer.strip():raise ValueError('Reviewer required')
        target=(settings.documents_dir/package['source']).resolve()
        if target.parent!=settings.documents_dir.resolve():raise ValueError('Invalid destination')
        manifest_path=settings.documents_dir/'metadata.json'
        manifest=DocumentLoader.load_metadata_manifest()
        metadata={**package['metadata'],'status':'approved','approved_by':reviewer.strip(),
                  'organization':organization.strip(),'country':country.strip().upper(),'language':language.strip(),
                  'approval_sha256':package['sha256']}
        document=DocumentLoader.load_document(path,{package['source']:metadata},relative_source=package['source'])
        facts=extract_cached(kb.client,document,package['source'])
        payload=prepare_payload([(package['source'],document,facts)],DocumentLoader.load_entity_metadata_manifest())
        payload['documents'][0]['source_sha256']=package['sha256']
        payload['documents'][0]['metadata_fingerprint']=hashlib.sha256(json.dumps(document.metadata,sort_keys=True).encode()).hexdigest()
        from .neo4j_store import validate_payload
        validate_payload(payload)
        generation=Neo4jStore.state()['generation']
        journal_path=package_path.parent/'journal.json'
        backup=package_path.parent/'previous_source.bin'
        if target.exists():shutil.copyfile(target,backup)
        journal={'phase':'installing','source':package['source'],'version':metadata['version'],
                 'metadata_fingerprint':payload['documents'][0]['metadata_fingerprint'],
                 'sha256':package['sha256'],'target':str(target),'backup':str(backup),
                 'had_file':target.exists(),'manifest':str(manifest_path),
                 'old_manifest':manifest if manifest_path.exists() else None}
        write_json(journal_path,journal)
        try:
            temporary=package_path.parent/'install.tmp';shutil.copyfile(path,temporary);temporary.replace(target)
            write_json(manifest_path,{**manifest,package['source']:metadata})
            result=Neo4jStore.publish(payload,reset=False,expected_generation=generation)
        except Exception:
            # A transport error may arrive after a commit. Recover by digest,
            # rather than blindly rolling files back over a committed graph.
            recover_uploads()
            if json.loads(journal_path.read_text(encoding='utf-8'))['phase']=='committed':
                result={'revision':Neo4jStore.state()['revision']}
            else:raise
        journal['phase']='committed';write_json(journal_path,journal)
        
        # Build and synchronize semantic index to match newly committed graph generation
        from scripts.build_semantic_graph_index import build_semantic_index
        from .semantic_index import IndexRegistry, StaleIndexError
        curr_state = Neo4jStore.state()
        build_semantic_index(scope=settings.neo4j_scope)
        pointer = IndexRegistry.get_current_pointer(settings.neo4j_scope)
        if not pointer or pointer.get('generation') != curr_state['generation']:
            raise StaleIndexError("Semantic index build completed but pointer does not match current graph generation")

        return {'filename':package['source'],'chunks':len(document.chunks),'facts':len(facts),
                'graph_revision':result['revision'],'status':'approved'}
