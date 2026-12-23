from app.rag.neo4j_store import Neo4jStore
result = Neo4jStore.refresh_entities(apply=True)
print("Entities refreshed in Neo4j:", result)
state = Neo4jStore.state()
print("New Neo4j state:", state)
