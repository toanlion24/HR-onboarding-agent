"""Verification of PROOF 2 and Controlled A/B Experiment: embedding_bfs vs embedding_only.
Executed inside hr-pilot-app container connecting to hr-pilot-neo4j.
Uses isolated test scope: hr-fixture-bfs-proof.
"""
import json
import os
import sys
import time
from uuid import uuid4

sys.stdout.reconfigure(encoding="utf-8")

FIXTURE_SCOPE = f"hr-fixture-bfs-{uuid4().hex[:8]}"
print(f"=== INITIALIZING FIXTURE ON SCOPE: {FIXTURE_SCOPE} ===")

from app.config import settings
from app.rag.graph_schema import entity, stable_id
from app.rag.neo4j_store import Neo4jStore, prepare_payload, entity_properties
from app.rag.passages import add_missing_passages
from app.rag.graph_retrieval import GraphRetrievalCoordinator, RetrievalConfig
from scripts.build_semantic_graph_index import build_semantic_index

# 1. Setup Fixture: Hub entity with 12 facts, target on page 2 (clause 7)
hub_ent = entity("Employee Welfare Fund", "Benefit")
hub_props = entity_properties(hub_ent)
hub_id = hub_props["entity_id"]

facts = []
chunks = []
target_evidence = "Emergency relief grant of 10 million VND is disbursed upon approved medical hospitalization."

doc_id = stable_id(FIXTURE_SCOPE, "welfare.md", "1")
for i in range(1, 13):
    chunk_id = stable_id(FIXTURE_SCOPE, "welfare.md", f"c{i}")
    ev_text = target_evidence if i == 7 else f"Administrative governance clause {i} defines internal review workflow."
    chunks.append({
        "chunk_id": chunk_id,
        "document_id": doc_id,
        "source": "welfare.md",
        "version": "1",
        "chunk_index": i,
        "content": f"Regulation clause {i}: {ev_text}",
        "citation": f"welfare.md#section_{i}",
        "status": "approved",
        "effective_from": "2026-01-01",
    })
    target_name = "Emergency Relief" if i == 7 else f"Clause {i}"
    target_ent = entity(target_name, "Benefit")
    target_props = entity_properties(target_ent)
    facts.append({
        "id": 2000 + i,
        "chunk_id": chunk_id,
        "document_id": doc_id,
        "source_doc": "welfare.md",
        "version": "1",
        "chunk_index": i,
        "citation": f"welfare.md#section_{i}",
        "source_entity_id": hub_id,
        "target_entity_id": target_props["entity_id"],
        "relation": "PROVIDES",
        "evidence": ev_text,
        "qualifiers": json.dumps({"clause": i}),
        "status": "approved",
        "review_status": "verified",
        "evidence_kind": "policy_statement",
        "source_node": "Employee Welfare Fund",
        "target_node": target_name,
    })

all_entities = [hub_props] + [entity_properties(entity(f"Clause {i}", "Benefit")) for i in range(1, 13) if i != 7] + [entity_properties(entity("Emergency Relief", "Benefit"))]

payload = {
    "sources": ["welfare.md"],
    "documents": [{
        "document_id": doc_id,
        "source": "welfare.md",
        "title": "Welfare Fund Policy",
        "file_type": "markdown",
        "version": "1",
        "status": "approved",
        "effective_from": "2026-01-01",
        "source_sha256": "fake_sha_welfare_ab",
        "metadata_fingerprint": "fake_fp_welfare_ab",
    }],
    "chunks": chunks,
    "entities": all_entities,
    "facts": facts,
}
add_missing_passages(payload)

# Scope isolation: set scope temporarily
original_scope = settings.neo4j_scope
settings.neo4j_scope = FIXTURE_SCOPE

try:
    pub = Neo4jStore.publish(payload, reset=True)
    generation = pub["generation"]
    print(f"[1] Published fixture graph to Neo4j. Generation: {generation}, Revision: {pub['revision']}")

    # Build semantic index for fixture scope
    build_summary = build_semantic_index(scope=FIXTURE_SCOPE)
    print(f"[2] Built semantic index: build_id={build_summary.get('build_id')}, generation={build_summary.get('generation')}")

    # PROOF 2 Verification
    print("\n" + "=" * 60)
    print("--- STEP 3.1: VERIFY PROOF 2 (Pagination at same depth) ---")
    print("=" * 60)
    coord_bfs = GraphRetrievalCoordinator(
        config=RetrievalConfig.from_settings(
            strategy="embedding_bfs",
            max_candidates_per_entity=5,  # Force pagination (12 facts / 5 per page = 3 pages)
            semantic_candidate_limit=2,
            result_limit=15,
            max_elapsed_ms=10000,
        ),
        scope=FIXTURE_SCOPE,
    )

    query = "Employee Welfare Fund"
    res_bfs = coord_bfs.retrieve(query)
    
    # Check Proof 2 requirements
    target_facts_bfs = [f for f in res_bfs.facts if "emergency relief grant" in f.evidence.lower()]
    proof2_found = len(target_facts_bfs) > 0
    target_fact_bfs = target_facts_bfs[0] if proof2_found else None
    depth_is_1 = target_fact_bfs.business_depth == 1 if target_fact_bfs else False
    
    adj_queries = [q for q in res_bfs.trace.get("queries_executed", []) if q.get("type") == "batch_adjacency"]
    pages_fetched = len(adj_queries)

    print(f"PROOF 2 Results:")
    print(f"  - Target fact (Fact 7) found: {proof2_found}")
    if target_fact_bfs:
        print(f"  - Fact ID: {target_fact_bfs.fact_id or target_fact_bfs.graph_id}")
        print(f"  - Business depth: {target_fact_bfs.business_depth} (Expected: 1)")
        print(f"  - Retrieval path: {target_fact_bfs.retrieval_path}")
        print(f"  - Score: {target_fact_bfs.score}")
    print(f"  - Total BFS pages fetched: {pages_fetched} (Expected >= 2)")
    print(f"  - Stop reason: {res_bfs.trace.get('stop_reason')}")
    print(f"  - Total facts discovered: {len(res_bfs.facts)}")
    print(f"  - Total facts selected: {len(res_bfs.selected_facts)}")

    assert proof2_found, "PROOF 2 FAILED: Fact 7 was not found!"
    assert depth_is_1, f"PROOF 2 FAILED: Expected depth 1, got {target_fact_bfs.business_depth}"
    assert pages_fetched >= 2, f"PROOF 2 FAILED: Expected >= 2 pages fetched, got {pages_fetched}"
    print(">>> PROOF 2 VERIFIED SUCCESSFULLY! <<<")

    # STEP 3.2: CONTROLLED A/B EXPERIMENT (embedding_bfs vs embedding_only)
    print("\n" + "=" * 60)
    print("--- STEP 3.2: CONTROLLED A/B EXPERIMENT ---")
    print(f"Query: '{query}' | Generation: {generation} | Score threshold: {settings.graph_semantic_score_threshold}")
    print("=" * 60)

    # CASE A: embedding_bfs
    print("\n[CASE A: embedding_bfs]")
    in_bfs_selected = any("emergency relief grant" in f.evidence.lower() for f in res_bfs.selected_facts)
    print(f"  1. BFS found target fact? {'YES' if proof2_found else 'NO'}")
    print(f"  2. Target fact entered context (selected_facts)? {'YES' if in_bfs_selected else 'NO'}")
    print(f"  3. Stop reason: {res_bfs.trace.get('stop_reason')}")
    print(f"  4. Evidence paths: {res_bfs.trace.get('evidence_paths', {})}")
    print(f"  5. Trace queries_executed count: {len(res_bfs.trace.get('queries_executed', []))}")
    for qe in res_bfs.trace.get("queries_executed", []):
        print(f"     * {qe.get('type')}: returned={qe.get('returned_count')}, time={qe.get('time_ms')}ms")

    # CASE B: embedding_only
    print("\n[CASE B: embedding_only (BFS disabled)]")
    coord_embed_only = GraphRetrievalCoordinator(
        config=RetrievalConfig.from_settings(
            strategy="embedding_only",
            semantic_candidate_limit=2,
            result_limit=15,
            max_elapsed_ms=10000,
        ),
        scope=FIXTURE_SCOPE,
    )
    res_embed_only = coord_embed_only.retrieve(query)
    
    in_embed_facts = any("emergency relief grant" in f.evidence.lower() for f in res_embed_only.facts)
    in_embed_selected = any("emergency relief grant" in f.evidence.lower() for f in res_embed_only.selected_facts)
    
    print(f"  1. Found target fact in candidate facts? {'YES' if in_embed_facts else 'NO'}")
    print(f"  2. Target fact entered context (selected_facts)? {'YES' if in_embed_selected else 'NO'}")
    print(f"  3. Stop reason: {res_embed_only.trace.get('stop_reason')}")
    print(f"  4. Evidence paths: {res_embed_only.trace.get('evidence_paths', {})}")
    print(f"  5. Trace queries_executed count: {len(res_embed_only.trace.get('queries_executed', []))}")
    for qe in res_embed_only.trace.get("queries_executed", []):
        print(f"     * {qe.get('type')}: returned={qe.get('returned_count')}, time={qe.get('time_ms')}ms")

    # Summary table
    print("\n" + "=" * 60)
    print("--- THREE MANDATORY OUTCOMES COMPARISON ---")
    print("=" * 60)
    print(f"Outcome 1: BFS found target fact?               -> {'YES (Found on Page 2)' if proof2_found else 'NO'}")
    print(f"Outcome 2: Target fact entered context?          -> {'YES (Admitted to selected_facts)' if in_bfs_selected else 'NO'}")
    print(f"Outcome 3: Target fact disappears when BFS off?  -> {'YES (0 target facts when embedding_only)' if not in_embed_selected else 'NO'}")
    print("=" * 60)

    # Save detailed traces to file
    ab_report = {
        "fixture_scope": FIXTURE_SCOPE,
        "generation": generation,
        "query": query,
        "proof_2": {
            "passed": proof2_found and depth_is_1 and (pages_fetched >= 2),
            "target_fact_id": (target_fact_bfs.fact_id or target_fact_bfs.graph_id) if target_fact_bfs else None,
            "business_depth": target_fact_bfs.business_depth if target_fact_bfs else None,
            "pages_fetched": pages_fetched,
            "stop_reason": res_bfs.trace.get("stop_reason"),
        },
        "ab_comparison": {
            "embedding_bfs": {
                "found_target_fact": proof2_found,
                "in_selected_facts": in_bfs_selected,
                "total_facts": len(res_bfs.facts),
                "selected_facts_count": len(res_bfs.selected_facts),
                "stop_reason": res_bfs.trace.get("stop_reason"),
                "queries_executed": res_bfs.trace.get("queries_executed"),
                "evidence_paths": res_bfs.trace.get("evidence_paths"),
            },
            "embedding_only": {
                "found_target_fact": in_embed_facts,
                "in_selected_facts": in_embed_selected,
                "total_facts": len(res_embed_only.facts),
                "selected_facts_count": len(res_embed_only.selected_facts),
                "stop_reason": res_embed_only.trace.get("stop_reason"),
                "queries_executed": res_embed_only.trace.get("queries_executed"),
                "evidence_paths": res_embed_only.trace.get("evidence_paths"),
            }
        }
    }
    with open("scratch/step3_ab_test_report.json", "w", encoding="utf-8") as f:
        json.dump(ab_report, f, ensure_ascii=False, indent=2)

finally:
    # Cleanup fixture scope from Neo4j
    print(f"\n[Cleanup] Removing fixture data for scope {FIXTURE_SCOPE} from Neo4j...")
    try:
        def cleanup_tx(tx):
            tx.run("MATCH (n:HRGraphV2 {scope: $scope}) DETACH DELETE n", scope=FIXTURE_SCOPE)
            tx.run("MATCH (n:Neo4jSyncState {scope: $scope}) DETACH DELETE n", scope=FIXTURE_SCOPE)
        Neo4jStore.write(cleanup_tx)
        print("[Cleanup] Done.")
    except Exception as e:
        print(f"[Cleanup Warning] {e}")
    settings.neo4j_scope = original_scope

print("\nStep 3 Verification and A/B Test Completed Successfully.")
