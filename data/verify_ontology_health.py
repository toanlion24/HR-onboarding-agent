from app.rag.neo4j_store import Neo4jStore
from app.rag.ontology import semantic_errors
from collections import Counter

cypher = """
MATCH (a:Entity {scope:$scope})-[:SUBJECT_OF]->(f:Fact {scope:$scope})-[:OBJECT]->(b:Entity {scope:$scope})
RETURN f.fact_id AS fid, f.relation AS rel, f.evidence AS ev, a.kind AS ak, a.name AS an, b.kind AS bk, b.name AS bn
"""

all_facts = Neo4jStore.query(cypher)
print(f"Total facts queried: {len(all_facts)}")

issues = Counter()
invalid_facts = []

for f in all_facts:
    errs = semantic_errors({'kind': f['ak'], 'name': f['an']}, f['rel'], {'kind': f['bk'], 'name': f['bn']}, f['ev'])
    if errs:
        for e in errs:
            issues[e] += 1
        invalid_facts.append((f['fid'], f['rel'], errs))

print(f"Total facts with semantic issues: {len(invalid_facts)} / {len(all_facts)}")
print("Remaining issue distribution:")
for k, v in issues.most_common():
    print(f"  {k}: {v}")
