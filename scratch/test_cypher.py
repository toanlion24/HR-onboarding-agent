import sys
sys.path.insert(0, ".")
import time
from app.config import settings
settings.neo4j_uri = 'bolt://127.0.0.1:7688'
from app.rag.neo4j_store import Neo4jStore

cypher = """
UNWIND ['766da0fd4621542b41ee6fe033d46aa71a1249d839c7131d1c2187884b965816'] AS eid
MATCH (e:HRGraphV2:Entity {scope:$scope, entity_id:eid})
CALL (e) {
  MATCH (e)-[:SUBJECT_OF]->(f:HRGraphV2:Fact {scope:$scope})
  RETURN f, 'forward' AS direction
  UNION
  MATCH (e)<-[:OBJECT]-(f:HRGraphV2:Fact {scope:$scope})
  RETURN f, 'reverse' AS direction
}
WITH DISTINCT f, e, direction
MATCH (d:HRGraphV2:Document {scope:$scope})-[:CONTAINS]->(c:HRGraphV2:Chunk {scope:$scope})-[:SUPPORTS]->(f)
MATCH (s:HRGraphV2:Entity {scope:$scope})-[:SUBJECT_OF]->(f)-[:OBJECT]->(t:HRGraphV2:Entity {scope:$scope})
WHERE f.status=$status AND c.status=$status AND d.status=$status
  AND coalesce(f.review_status,'')<>'quarantined'
  AND coalesce(d.effective_from,'')<=$as_of AND coalesce(c.effective_from,'')<=$as_of
  AND coalesce(f.evidence,'')<>'' AND coalesce(f.chunk_id,'')<>''
  AND f.chunk_id=c.chunk_id AND f.source_doc=c.source AND f.version=c.version
  AND f.document_id=d.document_id AND f.version=d.version AND NOT f.source_doc IN $ambiguous
RETURN DISTINCT properties(f) AS row,
       s.metadata_json AS source_metadata,
       t.metadata_json AS target_metadata,
       s.entity_id AS s_id, s.name AS s_name, s.kind AS s_kind,
       t.entity_id AS t_id, t.name AS t_name, t.kind AS t_kind,
       c.content AS chunk_context,
       e.entity_id AS seed_entity_id
ORDER BY row.id
LIMIT 20
"""
t0 = time.monotonic()
res = Neo4jStore.query(cypher, scope=settings.neo4j_scope, status='approved', as_of='2026-11-03', ambiguous=[])
print('Results:', len(res), 'in', round((time.monotonic()-t0)*1000, 2), 'ms')
for r in res[:3]:
    print(r['row']['id'], r['row']['evidence'][:60])
