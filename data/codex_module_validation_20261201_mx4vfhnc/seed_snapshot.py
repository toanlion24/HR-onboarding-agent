import gzip
import hashlib
import json
from collections import defaultdict
from pathlib import Path
from app.rag.neo4j_store import Neo4jStore

p = Path("data/graph_optimization/validation_20261117_post_chunk/graph_before.json.gz")
raw = p.read_bytes()
snapshot = json.loads(gzip.decompress(raw))
assert snapshot["scope"] == "hr-onboarding-agent"
db = Neo4jStore
db.ensure_schema()

nodes, rels = defaultdict(list), defaultdict(list)
for node in snapshot["nodes"]:
    labels = tuple(sorted(node["labels"]))
    assert set(labels) <= {"HRGraphV2", "GraphState", "Document", "Chunk", "Entity", "Fact"}, labels
    nodes[labels].append({**node["properties"], "_audit_import_id": str(node["id"])})
for relation in snapshot["relationships"]:
    kind = relation["type"]
    assert kind in {"CONTAINS", "SUPPORTS", "SUBJECT_OF", "OBJECT"}, kind
    rels[kind].append({"source": str(relation["source"]), "target": str(relation["target"]), "p": relation["properties"]})

def import_snapshot(tx):
    for labels, rows in nodes.items():
        tx.run(f"UNWIND $rows AS props CREATE (n:{':'.join(labels)}) SET n=props", rows=rows).consume()

db.write(import_snapshot)
db.write(lambda tx: tx.run("CREATE INDEX audit_import_id IF NOT EXISTS FOR (n:HRGraphV2) ON (n._audit_import_id)").consume())
db.query("CALL db.awaitIndexes(30)")
def import_relationships(tx):
    for kind, rows in rels.items():
        tx.run(f"""UNWIND $rows AS row
            MATCH (a:HRGraphV2 {{_audit_import_id: row.source}}), (b:HRGraphV2 {{_audit_import_id: row.target}})
            CREATE (a)-[r:{kind}]->(b) SET r=row.p""", rows=rows).consume()
    tx.run("MATCH (n:HRGraphV2) REMOVE n._audit_import_id").consume()
db.write(import_relationships)
counts = db.query("MATCH (n:HRGraphV2 {scope:$scope}) OPTIONAL MATCH (n)-[r]->() RETURN count(DISTINCT n) AS nodes, count(r) AS relationships")[0]
assert counts == {"nodes": len(snapshot["nodes"]), "relationships": len(snapshot["relationships"])}, counts
state = db.state()
print(json.dumps({"sha256":hashlib.sha256(raw).hexdigest(),"counts":counts,"state":{k:state[k] for k in ("revision","generation","schema_version")}}))

