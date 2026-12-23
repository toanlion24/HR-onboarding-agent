from app.rag.neo4j_store import Neo4jStore
import json

rows = Neo4jStore.read(lambda tx: tx.run(
    "MATCH (f:HRGraphV2:Fact {scope:'hr-onboarding-agent'}) WHERE f.evidence CONTAINS 'Manages own time' "
    "RETURN f.fact_id AS fid, f.relation AS rel, f.source_node AS src, f.target_node AS tgt, f.review_status AS status"
).data())
print(json.dumps(rows, indent=2))
