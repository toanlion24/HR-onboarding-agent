from app.rag.neo4j_store import Neo4jStore
names = [
    'the items you select must be for yourself',
    'Client issued laptop is lost or stolen',
    "monthly 'salary sacrifice'",
    'hire period',
    'outstanding amount',
    'contact your Delivery Manager'
]
rows = Neo4jStore.query("""
    MATCH (e:HRGraphV2:Entity {scope:$scope})
    WHERE e.name IN $names
    RETURN e.name AS name, e.kind AS kind
""", names=names)
for r in rows:
    print(r['kind'], ':', r['name'])
