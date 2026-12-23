from app.rag.neo4j_store import Neo4jStore

def q(tx):
    res = tx.run("""
        MATCH (d:HRGraphV2:Document {scope:'hr-pilot'})-[:CONTAINS]->(c:HRGraphV2:Chunk {scope:'hr-pilot'})
        WHERE c.chunk_index = 9 OR toLower(c.content) CONTAINS 'excused'
        OPTIONAL MATCH (c)-[:SUPPORTS]->(f:HRGraphV2:Fact {scope:'hr-pilot'})
        RETURN c.chunk_index AS idx, c.chunk_id AS cid, c.citation AS cit, count(f) AS fact_count, collect(f.id) AS fact_ids, substring(c.content, 0, 150) AS snip
    """).data()
    
    # Also get all facts for chunk 9
    facts = tx.run("""
        MATCH (c:HRGraphV2:Chunk {scope:'hr-pilot', chunk_index: 9})-[:SUPPORTS]->(f:HRGraphV2:Fact {scope:'hr-pilot'})
        RETURN properties(f) AS f
    """).data()
    return {"chunks": res, "facts": facts}

res = Neo4jStore.read(q)
print("Chunks found:", len(res["chunks"]))
for c in res["chunks"]:
    print(f"idx={c['idx']}, cit={c['cit']}, fact_count={c['fact_count']}, fact_ids={c['fact_ids']}")
    print("  content:", c['snip'])

print("\nFacts for chunk 9:")
for f in res["facts"]:
    print("Fact:", f['f'])
