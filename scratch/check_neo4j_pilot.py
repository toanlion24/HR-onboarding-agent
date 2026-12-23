"""Diagnostic script for Section 1: Neo4j Data Verification on scope hr-pilot."""
import json
from app.config import settings
from app.rag.neo4j_store import Neo4jStore
from app.rag.semantic_index import IndexRegistry

scope = settings.neo4j_scope
print(f"=== CHECKING NEO4J ON SCOPE: {scope} ===")

# 1. Health & Stats
stats = Neo4jStore.stats()
ptr = IndexRegistry.get_current_pointer(scope)

print("\n--- STATS ---")
print(f"Graph Generation: {stats.get('generation')}")
print(f"Index Generation: {ptr.get('generation') if ptr else None}")
print(f"Index Build ID:   {ptr.get('build_id') if ptr else None}")
print(f"Indexed Chunks:   {stats.get('indexed_chunks')}")
print(f"Approved Chunks:  {stats.get('approved_chunks')}")
print(f"Graph Nodes:      {stats.get('graph_nodes')}")
print(f"Graph Edges:      {stats.get('graph_edges')}")
print(f"Sources Count:    {len(stats.get('sources', []))}")
for s in stats.get('sources', []):
    print(f"  - {s.get('source')}: chunks={s.get('chunks')}, status={s.get('status')}, ver={s.get('version')}")

# 2. Cypher queries for bao-cao-smart-classroom (1).pdf
pdf_source = "bao-cao-smart-classroom (1).pdf"

def query_tx(tx):
    # Chunks count
    chunk_rows = tx.run("""
        MATCH (d:HRGraphV2:Document {scope:$scope, source:$source})-[:CONTAINS]->(c:HRGraphV2:Chunk {scope:$scope})
        RETURN count(c) AS chunk_count, collect(c.status) AS statuses
    """, scope=scope, source=pdf_source).single()

    # Fact path integrity: Document -> Chunk -> Fact
    fact_paths = tx.run("""
        MATCH (d:HRGraphV2:Document {scope:$scope, source:$source})-[:CONTAINS]->(c:HRGraphV2:Chunk {scope:$scope})-[:SUPPORTS]->(f:HRGraphV2:Fact {scope:$scope})
        RETURN count(f) AS total_supported_facts
    """, scope=scope, source=pdf_source).single()

    # Total facts for this document
    doc_facts = tx.run("""
        MATCH (f:HRGraphV2:Fact {scope:$scope, source_doc:$source})
        RETURN count(f) AS total_doc_facts,
               count(DISTINCT f.evidence_kind) AS kinds,
               collect(DISTINCT f.evidence_kind) AS evidence_kinds
    """, scope=scope, source=pdf_source).single()

    # Check evidence substring containment
    mismatched = tx.run("""
        MATCH (d:HRGraphV2:Document {scope:$scope, source:$source})-[:CONTAINS]->(c:HRGraphV2:Chunk {scope:$scope})-[:SUPPORTS]->(f:HRGraphV2:Fact {scope:$scope})
        WHERE f.chunk_id = c.chunk_id AND NOT (c.content CONTAINS f.evidence)
        RETURN f.id AS id, f.evidence AS ev, substring(c.content, 0, 100) AS snippet
    """, scope=scope, source=pdf_source).data()

    # Sample facts for EX-01
    ex01_facts = tx.run("""
        MATCH (d:HRGraphV2:Document {scope:$scope, source:$source})-[:CONTAINS]->(c:HRGraphV2:Chunk {scope:$scope})-[:SUPPORTS]->(f:HRGraphV2:Fact {scope:$scope})
        OPTIONAL MATCH (s:HRGraphV2:Entity {scope:$scope})-[:SUBJECT_OF]->(f)-[:OBJECT]->(t:HRGraphV2:Entity {scope:$scope})
        WHERE toLower(f.evidence) CONTAINS 'ex-01' OR toLower(c.content) CONTAINS 'ex-01'
           OR toLower(s.name) CONTAINS 'ex-01' OR toLower(t.name) CONTAINS 'ex-01'
        RETURN properties(f) AS fact, properties(c) AS chunk, s.name AS s_name, s.kind AS s_kind, t.name AS t_name, t.kind AS t_kind
    """, scope=scope, source=pdf_source).data()

    # Sample facts for đi muộn / 08:10 / 10 phút
    late_facts = tx.run("""
        MATCH (d:HRGraphV2:Document {scope:$scope, source:$source})-[:CONTAINS]->(c:HRGraphV2:Chunk {scope:$scope})-[:SUPPORTS]->(f:HRGraphV2:Fact {scope:$scope})
        OPTIONAL MATCH (s:HRGraphV2:Entity {scope:$scope})-[:SUBJECT_OF]->(f)-[:OBJECT]->(t:HRGraphV2:Entity {scope:$scope})
        WHERE toLower(f.evidence) CONTAINS 'muộn' OR toLower(f.evidence) CONTAINS 'late'
           OR toLower(f.evidence) CONTAINS '08:10' OR toLower(f.evidence) CONTAINS '10 phút'
           OR toLower(c.content) CONTAINS '08:10' OR toLower(c.content) CONTAINS '10 phút'
        RETURN properties(f) AS fact, properties(c) AS chunk, s.name AS s_name, s.kind AS s_kind, t.name AS t_name, t.kind AS t_kind
    """, scope=scope, source=pdf_source).data()

    # Search in chunks for EX-01 and S001 text directly
    ex01_chunks = tx.run("""
        MATCH (d:HRGraphV2:Document {scope:$scope, source:$source})-[:CONTAINS]->(c:HRGraphV2:Chunk {scope:$scope})
        WHERE toLower(c.content) CONTAINS 'ex-01' OR toLower(c.content) CONTAINS 's001'
        RETURN c.chunk_id AS chunk_id, c.citation AS citation, c.chunk_index AS idx, substring(c.content, 0, 300) AS snippet
    """, scope=scope, source=pdf_source).data()

    # Search in chunks for 08:10 / muộn
    late_chunks = tx.run("""
        MATCH (d:HRGraphV2:Document {scope:$scope, source:$source})-[:CONTAINS]->(c:HRGraphV2:Chunk {scope:$scope})
        WHERE toLower(c.content) CONTAINS '08:10' or (toLower(c.content) CONTAINS 'muộn' AND toLower(c.content) CONTAINS '10 phút')
        RETURN c.chunk_id AS chunk_id, c.citation AS citation, c.chunk_index AS idx, substring(c.content, 0, 300) AS snippet
    """, scope=scope, source=pdf_source).data()

    return {
        "chunk_count": chunk_rows["chunk_count"],
        "total_supported_facts": fact_paths["total_supported_facts"],
        "total_doc_facts": doc_facts["total_doc_facts"],
        "evidence_kinds": doc_facts["evidence_kinds"],
        "mismatched_evidence": len(mismatched),
        "ex01_facts": ex01_facts,
        "late_facts": late_facts,
        "ex01_chunks": ex01_chunks,
        "late_chunks": late_chunks,
    }

res = Neo4jStore.read(query_tx)
print("\n--- PDF CHUNKS & PATH INTEGRITY ---")
print(f"Chunks for {pdf_source}: {res['chunk_count']} (Expected: 65)")
print(f"Supported facts (Doc->Chunk->Fact): {res['total_supported_facts']}")
print(f"Total doc facts: {res['total_doc_facts']}")
print(f"Evidence kinds: {res['evidence_kinds']}")
print(f"Mismatched evidence (evidence not in chunk.content): {res['mismatched_evidence']}")

print(f"\n--- EX-01 & S001 CHUNKS FOUND ({len(res['ex01_chunks'])}) ---")
for c in res['ex01_chunks']:
    print(f"Chunk idx={c['idx']}, citation={c['citation']}, chunk_id={c['chunk_id']}")
    print(f"Snippet: {c['snippet']}...\n")

print(f"--- EX-01 & S001 FACTS IN GRAPH ({len(res['ex01_facts'])}) ---")
for f in res['ex01_facts']:
    fact_data = f['fact']
    c_data = f['chunk']
    print(f"Fact ID={fact_data.get('id')}, citation={c_data.get('citation')}, evidence_kind={fact_data.get('evidence_kind')}")
    print(f"Triple: ({f['s_name']}: {f['s_kind']}) --[{fact_data.get('relation')}]--> ({f['t_name']}: {f['t_kind']})")
    print(f"Evidence: {fact_data.get('evidence')}\n")

print(f"\n--- LATE / 08:10 CHUNKS FOUND ({len(res['late_chunks'])}) ---")
for c in res['late_chunks']:
    print(f"Chunk idx={c['idx']}, citation={c['citation']}, chunk_id={c['chunk_id']}")
    print(f"Snippet: {c['snippet']}...\n")

print(f"--- LATE / 08:10 FACTS IN GRAPH ({len(res['late_facts'])}) ---")
for f in res['late_facts']:
    fact_data = f['fact']
    c_data = f['chunk']
    print(f"Fact ID={fact_data.get('id')}, citation={c_data.get('citation')}, evidence_kind={fact_data.get('evidence_kind')}")
    print(f"Triple: ({f['s_name']}: {f['s_kind']}) --[{fact_data.get('relation')}]--> ({f['t_name']}: {f['t_kind']})")
    print(f"Evidence: {fact_data.get('evidence')}\n")
