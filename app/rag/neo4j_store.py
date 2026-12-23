"""Authoritative Neo4j graph; scoped, atomic writes and no alternate backend."""
import hashlib
import json
from functools import lru_cache
from pathlib import PurePosixPath
from uuid import uuid4
from datetime import datetime, timezone

from neo4j import GraphDatabase, READ_ACCESS, unit_of_work
from neo4j.exceptions import ServiceUnavailable, SessionExpired, TransientError, AuthError, ClientError

from ..config import settings
from .aliases import aliases_for
from .graph_schema import ENTITY_TYPES, RELATIONS, entity, normalized, stable_id
from .node_metadata import for_entity
from .topics import document_aliases_for


class GraphUnavailable(Exception):
    pass


class GraphConflict(Exception):
    pass


DEPENDENCY_ERRORS = (ServiceUnavailable, SessionExpired, TransientError, AuthError)
_drivers = set()
_UNSET = object()


@lru_cache(maxsize=4)
def _driver(uri, user, password):
    driver = GraphDatabase.driver(uri, auth=(user,password), connection_timeout=3,
                                 connection_acquisition_timeout=5, max_transaction_retry_time=3)
    try:
        driver.verify_connectivity()
    except Exception:
        driver.close()
        raise
    _drivers.add(driver)
    return driver


def document_aliases(source, title):
    names = {title,PurePosixPath(source).stem.replace('_',' ').replace('-',' ')}
    names.update(document_aliases_for(title))
    for label in ENTITY_TYPES:
        names.update(aliases_for(title,label))
    return sorted({normalized(name) for name in names if normalized(name) not in {'readme','index','document'}})


def entity_properties(node, manifest=None):
    kind = node.get('kind',node.get('label'))
    identity = node.get('entity_id',node.get('id'))
    metadata = (for_entity(node['name'],kind,manifest) if manifest is not None
                else json.loads(node.get('metadata_json',node.get('metadata','{}'))))
    base = set(node.get('base_aliases',node.get('aliases',[])))
    base.update(entity(node['name'],kind)['aliases'])
    aliases = base | {metadata[key] for key in ('display_name_vi','display_name_en') if metadata.get(key)}
    result = {'entity_id':identity,'name':node['name'],'kind':kind,
              'base_aliases':sorted({normalized(a) for a in base}),
              'aliases':sorted({normalized(a) for a in aliases}),
              'metadata_json':json.dumps(metadata,ensure_ascii=False,sort_keys=True),
              'tags':metadata.get('tags',[]),'normalized_name':metadata.get('normalized_name',normalized(node['name']))}
    result.update({key:metadata.get(key) for key in ('display_name_vi','display_name_en','description','external_id')})
    return result


def fact_identity(f):
    return stable_id(f['chunk_id'],f['source_entity_id'],f['relation'],f['target_entity_id'],
                     f['evidence'],json.dumps(json.loads(f['qualifiers']),sort_keys=True,ensure_ascii=False))


class Neo4jStore:
    @staticmethod
    def close():
        for driver in tuple(_drivers):
            driver.close()
        _drivers.clear()
        _driver.cache_clear()

    @staticmethod
    def driver():
        try:
            return _driver(settings.neo4j_uri,settings.neo4j_user,settings.neo4j_password)
        except DEPENDENCY_ERRORS as exc:
            raise GraphUnavailable('Không kết nối được Neo4j.') from exc

    @classmethod
    def read(cls, callback, *, timeout=None):
        if timeout is not None and timeout <= 0:
            raise GraphUnavailable('Graph read deadline exhausted.')
        try:
            with cls.driver().session(database=settings.neo4j_database,default_access_mode=READ_ACCESS) as session:
                work = unit_of_work(timeout=min(20.0, timeout) if timeout is not None else 20)(callback)
                # A bounded retrieval operation must not restart a transaction
                # after its deadline through the driver's managed retry loop.
                if timeout is not None:
                    with session.begin_transaction(timeout=min(20.0, timeout)) as tx:
                        return callback(tx)
                return session.execute_read(work)
        except ClientError as exc:
            if (exc.code or '').startswith('Neo.ClientError.Transaction.TransactionTimedOut'):
                raise GraphUnavailable('Neo4j read exceeded its transaction deadline.') from exc
            raise
        except DEPENDENCY_ERRORS as exc:
            raise GraphUnavailable('Neo4j tạm thời không khả dụng.') from exc

    @classmethod
    def write(cls, callback):
        try:
            with cls.driver().session(database=settings.neo4j_database) as session:
                return session.execute_write(unit_of_work(timeout=120)(callback))
        except DEPENDENCY_ERRORS as exc:
            raise GraphUnavailable('Neo4j tạm thời không khả dụng; graph chưa được thay thế.') from exc

    @classmethod
    def query(cls, cypher, **parameters):
        parameters.setdefault('scope', settings.neo4j_scope)
        return cls.read(lambda tx: tx.run(cypher, **parameters).data())

    @classmethod
    def ensure_schema(cls):
        # Constraints are scoped; other applications/databases are never cleared.
        statements = [
            'CREATE CONSTRAINT hr_graph_v2_identity IF NOT EXISTS FOR (n:HRGraphV2) REQUIRE (n.scope,n.entity_id) IS UNIQUE',
            'CREATE CONSTRAINT hr_graph_v2_document IF NOT EXISTS FOR (n:Document) REQUIRE (n.scope,n.document_id,n.version) IS UNIQUE',
            'CREATE CONSTRAINT hr_graph_v2_chunk IF NOT EXISTS FOR (n:Chunk) REQUIRE (n.scope,n.chunk_id) IS UNIQUE',
            'CREATE CONSTRAINT hr_graph_primary_fact IF NOT EXISTS FOR (n:Fact) REQUIRE (n.scope,n.fact_id) IS UNIQUE',
            'CREATE CONSTRAINT hr_graph_state IF NOT EXISTS FOR (n:GraphState) REQUIRE n.scope IS UNIQUE',
            'CREATE INDEX hr_graph_document_source IF NOT EXISTS FOR (n:Document) ON (n.scope,n.source)',
        ]
        try:
            with cls.driver().session(database=settings.neo4j_database) as session:
                for statement in statements:
                    session.run(statement).consume()
        except DEPENDENCY_ERRORS as exc:
            raise GraphUnavailable('Không khởi tạo được schema Neo4j.') from exc

    @classmethod
    def state(cls, *, scope=None, timeout=None):
        active_scope = scope or settings.neo4j_scope
        cypher = 'MATCH (s:HRGraphV2:GraphState {scope:$scope}) RETURN properties(s) AS state'
        rows = (cls.query(cypher, scope=active_scope) if timeout is None else cls.read(
            lambda tx: tx.run(cypher, scope=active_scope).data(), timeout=timeout))
        if not rows or not rows[0]['state'].get('ready') or rows[0]['state'].get('schema_version') != 3:
            raise GraphUnavailable('Neo4j chưa được khởi tạo graph primary v3. Chạy migration hoặc ingest trước.')
        return rows[0]['state']

    @classmethod
    def fingerprint(cls):
        state = cls.state()
        return hashlib.sha256(json.dumps({'scope':settings.neo4j_scope,'generation':state['generation'],
                                          'revision':state['revision']},sort_keys=True).encode()).hexdigest()

    @staticmethod
    def _lock(tx, expected_generation=_UNSET):
        state = tx.run('''MERGE (s:HRGraphV2:GraphState {scope:$scope})
            ON CREATE SET s.revision=0,s.ready=false,s.next_fact_id=0
            SET s.write_lock=coalesce(s.write_lock,0)+1 RETURN properties(s) AS state''',scope=settings.neo4j_scope).single()['state']
        if expected_generation is not _UNSET and state.get('generation') != expected_generation:
            raise GraphConflict('Graph đã thay đổi trong lúc chuẩn bị dữ liệu. Vui lòng chạy lại thao tác.')
        return state

    @staticmethod
    def _advance(tx, next_fact_id=None):
        params = {'scope':settings.neo4j_scope,'generation':uuid4().hex,'next_id':next_fact_id}
        return dict(tx.run('''MATCH (s:GraphState {scope:$scope}) SET s.ready=true,s.schema_version=3,
            s.revision=coalesce(s.revision,0)+1,s.generation=$generation,
            s.next_fact_id=coalesce($next_id,s.next_fact_id,0)
            RETURN s.revision AS revision,s.generation AS generation''',**params).single())

    @classmethod
    def publish(cls, payload, reset=True, expected_generation=_UNSET, *, validate_ontology=True):
        # Exact historical restores may predate the current ontology. Provenance
        # and identity validation always run; normal ingest keeps strict checks.
        validate_payload(payload, check_ontology=validate_ontology)
        def commit(tx):
            state = cls._lock(tx,expected_generation)
            scope = settings.neo4j_scope
            if reset:
                tx.run('MATCH (n:HRGraphV2 {scope:$scope}) WHERE NOT n:GraphState DETACH DELETE n',scope=scope).consume()
            else:
                tx.run('''MATCH (n:HRGraphV2 {scope:$scope})
                    WHERE (n:Document AND n.source IN $sources) OR (n:Chunk AND n.source IN $sources)
                       OR (n:Fact AND n.source_doc IN $sources) DETACH DELETE n''',scope=scope,sources=payload['sources']).consume()
            documents = [dict(d,scope=scope) for d in payload['documents']]
            chunks = [dict(c,scope=scope) for c in payload['chunks']]
            nodes = [dict(n,scope=scope) for n in payload['entities']]
            # Preserve imported IDs; reserve monotonically increasing IDs for new facts.
            next_id = max([state.get('next_fact_id',0)]+[f.get('id',0) for f in payload['facts']])
            facts = []
            for f in payload['facts']:
                value = dict(f,scope=scope)
                if 'id' not in value:
                    next_id += 1
                    value['id'] = next_id
                facts.append(value)
            tx.run('''UNWIND $rows AS row MERGE (d:HRGraphV2:Document {scope:$scope,document_id:row.document_id,version:row.version})
                SET d += row''',rows=documents,scope=scope).consume()
            tx.run('''UNWIND $rows AS row CREATE (c:HRGraphV2:Chunk) SET c=row
                WITH c MATCH (d:HRGraphV2:Document {scope:$scope,document_id:c.document_id,version:c.version})
                CREATE (d)-[:CONTAINS]->(c)''',rows=chunks,scope=scope).consume()
            tx.run('''UNWIND $rows AS row MERGE (e:HRGraphV2:Entity {scope:$scope,entity_id:row.entity_id})
                SET e += row''',rows=nodes,scope=scope).consume()
            record = tx.run('''UNWIND $rows AS row
                MATCH (a:HRGraphV2:Entity {scope:$scope,entity_id:row.source_entity_id})
                MATCH (b:HRGraphV2:Entity {scope:$scope,entity_id:row.target_entity_id})
                MATCH (c:HRGraphV2:Chunk {scope:$scope,chunk_id:row.chunk_id})
                CREATE (f:HRGraphV2:Fact) SET f=row
                CREATE (a)-[:SUBJECT_OF]->(f)-[:OBJECT]->(b)
                CREATE (c)-[:SUPPORTS]->(f) RETURN count(f) AS count''',rows=facts,scope=scope).single()
            if (record['count'] if record else 0) != len(facts):
                raise ValueError('Missing endpoints/chunks during publication; transaction rolled back')
            tx.run('MATCH (e:HRGraphV2:Entity {scope:$scope}) WHERE NOT (e)--() DELETE e',scope=scope).consume()
            return cls._advance(tx,next_id)
        return cls.write(commit)

    @classmethod
    def stats(cls):
        state = cls.state()
        counts = cls.query('''MATCH (n:HRGraphV2 {scope:$scope}) RETURN
            sum(CASE WHEN n:Chunk THEN 1 ELSE 0 END) AS indexed_chunks,
            sum(CASE WHEN n:Chunk AND n.status='approved' THEN 1 ELSE 0 END) AS approved_chunks,
            sum(CASE WHEN n:Entity THEN 1 ELSE 0 END) AS graph_nodes,
            sum(CASE WHEN n:Fact THEN 1 ELSE 0 END) AS graph_edges,
            sum(CASE WHEN n:Fact AND (coalesce(n.evidence,'')='' OR coalesce(n.chunk_id,'')='') THEN 1 ELSE 0 END) AS graph_legacy_edges''')[0]
        sources = cls.query('''MATCH (d:HRGraphV2:Document {scope:$scope})
            OPTIONAL MATCH (d)-[:CONTAINS]->(c:Chunk)
            RETURN d.source AS source,d.title AS title,d.file_type AS file_type,d.department AS department,
                d.effective_from AS effective_from,d.version AS version,d.approved_by AS approved_by,
                d.status AS status,count(c) AS chunks ORDER BY title''')
        return {**counts,'graph_requires_reindex':bool(counts['graph_legacy_edges']),'sources':sources,
                'graph_revision':state['revision'],'generation':state.get('generation'),'graph_store':'neo4j'}

    @classmethod
    def list_nodes(cls, limit=50, offset=0, label=None, tag=None):
        rows = cls.query('''MATCH (e:HRGraphV2:Entity {scope:$scope})
            WHERE ($label IS NULL OR e.kind=$label) AND ($tag IS NULL OR $tag IN e.tags)
            RETURN e.entity_id AS entity_id,e.name AS name,e.kind AS label,e.metadata_json AS metadata
            ORDER BY label,name,entity_id''',label=label,tag=tag)
        return {'total':len(rows),'limit':limit,'offset':offset,
                'nodes':[{**r,'metadata':json.loads(r['metadata'])} for r in rows[offset:offset+limit]]}

    @classmethod
    def refresh_entities(cls, manifest=None, apply=False):
        def work(tx):
            if apply:
                cls._lock(tx)
            nodes = [r['p'] for r in tx.run('MATCH (e:HRGraphV2:Entity {scope:$scope}) RETURN properties(e) AS p',scope=settings.neo4j_scope)]
            changes = [entity_properties(n,manifest) for n in nodes]
            changed = [p for n,p in zip(nodes,changes) if any(n.get(key)!=value for key,value in p.items())]
            if apply and changed:
                tx.run('''UNWIND $rows AS row MATCH (e:HRGraphV2:Entity {scope:$scope,entity_id:row.entity_id})
                    SET e += row''',rows=changed,scope=settings.neo4j_scope).consume()
                cls._advance(tx)
            return {'applied':apply,'total_entities':len(nodes),'entities_updated':len(changed),
                    'entities_with_custom_metadata':sum((normalized(n['name']),n['kind']) in (manifest or {}) for n in nodes)}
        return cls.write(work) if apply else cls.read(work)

    @classmethod
    def refresh_document_aliases(cls, apply=False):
        def work(tx):
            if apply:cls._lock(tx)
            docs=tx.run('MATCH (d:HRGraphV2:Document {scope:$scope}) RETURN d.source AS source,d.title AS title,d.version AS version,d.aliases AS aliases',scope=settings.neo4j_scope).data()
            changes=[]
            for doc in docs:
                aliases=sorted(set(doc['aliases'] or []) | set(document_aliases(doc['source'],doc['title'])))
                if aliases!=sorted(doc['aliases'] or []):changes.append({**doc,'aliases':aliases})
            if apply and changes:
                tx.run('UNWIND $rows AS row MATCH (d:HRGraphV2:Document {scope:$scope,source:row.source,version:row.version}) SET d.aliases=row.aliases',rows=changes,scope=settings.neo4j_scope).consume()
                cls._advance(tx)
            return {'applied':apply,'documents_updated':len(changes),'total_documents':len(docs)}
        return cls.write(work) if apply else cls.read(work)

    @classmethod
    def export(cls):
        def work(tx):
            nodes = tx.run('MATCH (n:HRGraphV2 {scope:$scope}) RETURN elementId(n) AS id,labels(n) AS labels,properties(n) AS properties',scope=settings.neo4j_scope).data()
            relationships = tx.run('''MATCH (a:HRGraphV2 {scope:$scope})-[r]->(b:HRGraphV2 {scope:$scope})
                RETURN elementId(a) AS source,elementId(b) AS target,type(r) AS type,properties(r) AS properties''',scope=settings.neo4j_scope).data()
            return {'scope':settings.neo4j_scope,'nodes':nodes,'relationships':relationships}
        return cls.read(work)


def validate_payload(p, *, check_ontology=True):
    documents = {(d['document_id'],d['version']):d for d in p['documents']}
    chunks = {c['chunk_id']:c for c in p['chunks']}
    nodes = {n['entity_id']:n for n in p['entities']}
    if len(documents)!=len(p['documents']) or len(chunks)!=len(p['chunks']) or len(nodes)!=len(p['entities']):
        raise ValueError('Duplicate document, chunk or entity identity')
    for n in nodes.values():
        if not n.get('entity_id') or n['kind'] not in ENTITY_TYPES:
            raise ValueError('Invalid entity')
    for c in chunks.values():
        d = documents.get((c['document_id'],c['version']))
        if not d or c['source']!=d['source'] or c['status']!=d['status'] or not c.get('content'):
            raise ValueError('Chunk/document provenance mismatch or missing content')
    seen = set()
    from .evidence import source_span
    from .ontology import semantic_errors
    for f in p['facts']:
        c = chunks.get(f['chunk_id'])
        if (not c or f['source_doc']!=c['source'] or f['document_id']!=c['document_id']
                or f['version']!=c['version'] or f['status']!=c['status']
                or f['source_entity_id'] not in nodes or f['target_entity_id'] not in nodes
                or f['relation'] not in RELATIONS or not f.get('evidence')):
            raise ValueError('Invalid fact/provenance; existing graph preserved')
        if (normalized(f['source_node'])!=normalized(nodes[f['source_entity_id']]['name'])
                or normalized(f['target_node'])!=normalized(nodes[f['target_entity_id']]['name'])):
            raise ValueError('Entity names do not match fact endpoints')
        source_span(c['content'],f['evidence'])
        errors = semantic_errors(nodes[f['source_entity_id']], f['relation'],
                                 nodes[f['target_entity_id']], f['evidence'])
        if check_ontology and errors:
            raise ValueError('Ontology violation: ' + ', '.join(errors))
        f['fact_id'] = fact_identity(f)
        if f['fact_id'] in seen:
            raise ValueError('Duplicate evidence fact')
        seen.add(f['fact_id'])


def prepare_payload(prepared, manifest):
    now = datetime.now(timezone.utc).isoformat()
    documents,chunks,facts,nodes = [],[],[],{}
    for source,document,extracted in prepared:
        m = document.metadata
        doc_id = stable_id(source)
        documents.append(dict(document_id=doc_id,source=source,title=document.title,file_type=document.file_type,
                              aliases=document_aliases(source,document.title),updated_at=now,**m))
        for index,chunk in enumerate(document.chunks,1):
            chunks.append(dict(document_id=doc_id,chunk_id=stable_id(doc_id,m['version'],str(index),chunk.content),
                               source=source,title=document.title,file_type=document.file_type,chunk_index=index,
                               content=chunk.content,citation=chunk.citation,updated_at=now,**m))
        for f in extracted:
            for n in (f['source'],f['target']):
                nodes[n['id']] = entity_properties(n,manifest)
            facts.append(dict(source_node=f['source']['name'],source_entity_id=f['source']['id'],
                              target_node=f['target']['name'],target_entity_id=f['target']['id'],relation=f['relation'],
                              source_doc=source,document_id=f['document_id'],chunk_id=f['chunk_id'],
                              chunk_index=f['chunk_index'],citation=f['citation'],evidence=f['evidence'],
                              qualifiers=json.dumps(f['qualifiers'],ensure_ascii=False,sort_keys=True),updated_at=now,
                              department=m['department'],version=m['version'],status=m['status'],
                              **{key:m.get(key,'') for key in ('language','country','policy_type','legal_review_status','organization')}))
    payload = {'sources':[source for source,_,_ in prepared],'documents':documents,'chunks':chunks,
               'entities':list(nodes.values()),'facts':facts}
    from .passages import add_missing_passages
    add_missing_passages(payload)
    return payload
