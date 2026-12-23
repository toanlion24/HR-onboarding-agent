"""Run the Neo4j teaching demo with scoped read-only queries, no LLM calls."""
import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.config import settings
from app.rag.neo4j_store import Neo4jStore

SOURCE_MATCH = """
MATCH (d:HRGraphV2:Document {scope:$scope,source:$source})
      -[:CONTAINS]->(c:HRGraphV2:Chunk {scope:$scope})
      -[:SUPPORTS]->(f:HRGraphV2:Fact {scope:$scope})
WHERE d.status='approved' AND c.status='approved' AND f.status='approved'
  AND coalesce(f.review_status,'') <> 'quarantined'
  AND d.document_id=c.document_id AND c.document_id=f.document_id
  AND d.source=c.source AND c.source=f.source_doc AND c.chunk_id=f.chunk_id
  AND d.version=c.version AND c.version=f.version
  AND coalesce(d.effective_from,'') <= $as_of
  AND coalesce(c.effective_from,'') <= $as_of
  AND coalesce(f.evidence,'') <> ''
"""

QUERIES = {
    '01_counts': """
MATCH (n:HRGraphV2 {scope:$scope})
RETURN count(n) AS total_nodes,
 sum(CASE WHEN n:Document THEN 1 ELSE 0 END) AS documents,
 sum(CASE WHEN n:Chunk THEN 1 ELSE 0 END) AS chunks,
 sum(CASE WHEN n:Entity THEN 1 ELSE 0 END) AS entities,
 sum(CASE WHEN n:Fact THEN 1 ELSE 0 END) AS facts,
 sum(CASE WHEN n:GraphState THEN 1 ELSE 0 END) AS graph_states
""",
    '02_relationships': """
MATCH (a:HRGraphV2 {scope:$scope})-[r]->(b:HRGraphV2 {scope:$scope})
RETURN type(r) AS physical_relationship, count(*) AS count
ORDER BY physical_relationship
""",
    '03_document': """
MATCH (d:HRGraphV2:Document {scope:$scope,source:$source})
RETURN d.source AS source,d.title AS title,d.version AS version,
       d.status AS status,d.country AS country,d.language AS language
ORDER BY version
""",
    '04_chunks': """
MATCH (d:HRGraphV2:Document {scope:$scope,source:$source})
      -[:CONTAINS]->(c:HRGraphV2:Chunk {scope:$scope})
WHERE c.version=d.version AND c.document_id=d.document_id
RETURN c.chunk_index AS chunk_index,c.citation AS citation,c.content AS original_text
ORDER BY chunk_index LIMIT 5
""",
    '05_entities': SOURCE_MATCH + """
MATCH (s:HRGraphV2:Entity {scope:$scope})-[:SUBJECT_OF]->(f)
      -[:OBJECT]->(t:HRGraphV2:Entity {scope:$scope})
RETURN DISTINCT s.name AS subject,s.kind AS subject_kind,
                t.name AS object,t.kind AS object_kind
ORDER BY subject,object LIMIT 12
""",
    '06_facts_with_evidence': SOURCE_MATCH + """
RETURN f.source_node AS subject,f.relation AS business_relation,
       f.target_node AS object,f.qualifiers AS qualifiers,
       f.evidence AS evidence,f.citation AS source_location,
       f.review_status AS review_status
ORDER BY business_relation,subject,object LIMIT 12
""",
    '07_answer_evidence': SOURCE_MATCH + """
WITH d,c,f WHERE f.relation IN ['HAS_LIMIT','APPLIES_TO','HAS_CONDITION','REQUIRES']
RETURN f.relation AS relation,f.source_node AS subject,f.target_node AS object,
       f.evidence AS evidence,f.qualifiers AS qualifiers,d.source AS source,c.citation AS citation
ORDER BY relation,subject,object LIMIT 12
""",
    '08_graph_paths': SOURCE_MATCH + """
MATCH p_source=(d)-[:CONTAINS]->(c)-[:SUPPORTS]->(f)
MATCH p_fact=(s:HRGraphV2:Entity {scope:$scope})-[:SUBJECT_OF]->(f)
             -[:OBJECT]->(t:HRGraphV2:Entity {scope:$scope})
RETURN p_source,p_fact LIMIT 6
""",
    '09_graph_state': """
MATCH (s:HRGraphV2:GraphState {scope:$scope})
RETURN s.schema_version AS schema_version,s.revision AS revision,
       s.generation AS generation,s.ready AS ready
""",
    '10_evidence_types': """
MATCH (f:HRGraphV2:Fact {scope:$scope})
RETURN coalesce(f.evidence_kind,'unspecified') AS evidence_kind,
       count(*) AS count,
       sum(CASE WHEN f.review_status='quarantined' THEN 1 ELSE 0 END) AS quarantined
ORDER BY evidence_kind
""",
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, default=ROOT/'docs/demo_graph_neo4j')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    as_of = date.today().isoformat()
    params = {'source':'benefits/season_ticket_loan.md','as_of':as_of}
    commands = [
        '// Read-only demo. Run each :param command separately in Neo4j Browser.',
        ':param scope => ' + json.dumps(settings.neo4j_scope),
        ':param source => ' + json.dumps(params['source']),
        ':param as_of => ' + json.dumps(as_of),
    ]
    for name, query in QUERIES.items():
        commands.extend(['\n// '+name, query.strip()+';'])
    (args.output/'demo.cypher').write_text('\n'.join(commands)+'\n', encoding='utf-8')
    before = Neo4jStore.fingerprint()
    results = {}
    try:
        for name, query in QUERIES.items():
            # Neo4jStore.query always uses the driver's read transaction API.
            rows = Neo4jStore.query(query, **params)
            if name == '08_graph_paths':
                results[name] = {'rows':len(rows),'path_lengths':[
                    {'source':len(row['p_source']),'fact':len(row['p_fact'])} for row in rows]}
            else:
                results[name] = rows
        after = Neo4jStore.fingerprint()
        result = {'scope':settings.neo4j_scope,'as_of':as_of,
            'before_fingerprint':before,'after_fingerprint':after,
            'generation_revision_unchanged':before==after,'results':results}
        (args.output/'verified_results.json').write_text(
            json.dumps(result,ensure_ascii=False,indent=2), encoding='utf-8')
        print(json.dumps({'output':str(args.output),'queries_tested':len(results),
            'rows_per_query':{k:len(v) if isinstance(v,list) else v['rows'] for k,v in results.items()},
            'generation_revision_unchanged':before==after},ensure_ascii=True))
    finally:
        Neo4jStore.close()


if __name__ == '__main__':
    main()
