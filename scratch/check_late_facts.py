from app.rag.neo4j_store import Neo4jStore

def q(tx):
    res = tx.run("""
        MATCH (c:HRGraphV2:Chunk {scope:'hr-pilot', source:'bao-cao-smart-classroom (1).pdf'})
        WHERE toLower(c.content) CONTAINS '08:10' 
           OR toLower(c.content) CONTAINS '10 phút' 
           OR toLower(c.content) CONTAINS 'br07'
        RETURN c.chunk_index AS idx, c.citation AS cit, c.content AS content
        ORDER BY idx
    """).data()
    print("=== CHUNKS FOR LATE / 08:10 / 10 PHUT ===")
    for r in res:
        print(f"Chunk {r['idx']} ({r['cit']})")
        print(r['content'][:600])
        print("-" * 50)

    f_res = tx.run("""
        MATCH (c:HRGraphV2:Chunk {scope:'hr-pilot', source:'bao-cao-smart-classroom (1).pdf'})-[:SUPPORTS]->(f:HRGraphV2:Fact)
        OPTIONAL MATCH (s:HRGraphV2:Entity)-[:SUBJECT_OF]->(f)-[:OBJECT]->(t:HRGraphV2:Entity)
        WHERE toLower(f.evidence) CONTAINS '08:10' 
           OR toLower(f.evidence) CONTAINS '10 phút' 
           OR toLower(f.evidence) CONTAINS 'br07' 
           OR toLower(f.evidence) CONTAINS 'muộn'
           OR toLower(f.evidence) CONTAINS 'late'
        RETURN f.id AS fid, f.relation AS rel, s.name AS s_name, t.name AS t_name, f.evidence AS ev, f.evidence_kind AS kind, c.citation AS cit
    """).data()
    print("\n=== FACTS FOR LATE / 08:10 / 10 PHUT ===")
    for r in f_res:
        print(f"Fact {r['fid']} ({r['cit']}), kind={r['kind']}, rel={r['rel']}: ({r['s_name']}) -> ({r['t_name']})")
        print(f"Evidence: {r['ev'][:300]}")
        print("-" * 50)

Neo4jStore.read(q)
