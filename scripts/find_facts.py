from app.rag.neo4j_store import Neo4jStore
facts = Neo4jStore.query("""
    MATCH (f:HRGraphV2:Fact {scope:$scope})
    WHERE (f.evidence CONTAINS '12 month' AND f.source_doc CONTAINS 'cycle')
       OR (f.evidence CONTAINS 'for yourself' AND f.source_doc CONTAINS 'cycle')
       OR (f.evidence CONTAINS 'final net pay' AND f.source_doc CONTAINS 'tech')
       OR (f.evidence CONTAINS 'Delivery Manager' AND f.evidence CONTAINS 'disable' AND f.source_doc CONTAINS 'lost')
    RETURN f.fact_id AS id, f.source_doc AS doc, f.source_node AS src, f.relation AS rel, f.target_node AS tgt, f.evidence AS ev
""")
for f in facts:
    print(f['doc'], '|', f['src'], f['rel'], f['tgt'], '|', f['ev'][:70])
print(f"Total matching facts: {len(facts)}")
