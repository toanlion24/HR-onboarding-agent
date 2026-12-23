"""End-to-End Pilot Verification Script for hr-onboarding-agent.

Demonstrates the three mandatory pilot readiness proofs:
1. Approve new document -> chat retrieves and cites it without manual index build scripts.
   Also verifies ingest without changes skips index build.
2. BFS discovers necessary evidence located on page 2+ while keeping same depth.
3. Graph/index dependency errors return HTTP 503 and auto-recover to HTTP 200.
"""
import copy
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4

# Ensure UTF-8 output on Windows
sys.stdout.reconfigure(encoding="utf-8")

if not os.environ.get("NEO4J_URI"):
    os.environ["NEO4J_URI"] = "bolt://127.0.0.1:7688"

from fastapi.testclient import TestClient
from app.config import settings
from app.main import app
from app.rag.graph_schema import entity, stable_id
from app.rag.graph_search import GraphSearch
from app.rag.graph_retrieval import GraphRetrievalCoordinator, RetrievalConfig, RetrievalPlan, Requirement, RetrievalUnavailable
from app.rag.loaders import DocumentLoader
from app.rag.models import GraphFact
from app.rag.neo4j_store import Neo4jStore, GraphUnavailable, prepare_payload, entity_properties
from app.rag.passages import add_missing_passages
from app.rag.semantic_index import IndexRegistry, StaleIndexError
from app.rag.service import HRKnowledgeBase
from app.rag.ingestion import stage_upload, approve_upload, recover_uploads
from app.rag.retrievers import GraphRetriever


def mock_llm_client(triples_sequence=None):
    """Create a mock LLM client that returns structured triples or completions."""
    client = Mock()
    client.with_options.return_value = client

    seq = list(triples_sequence or [])

    def create_side_effect(*args, **kwargs):
        messages = kwargs.get("messages", [])
        if messages:
            sys_msg = messages[0].get("content", "")
            user_msg = messages[-1].get("content", "")
            # Check if this is an answer generation prompt
            if "Tài liệu nội bộ liên quan" in user_msg or "Câu hỏi của nhân viên" in user_msg:
                # Answer generation
                return SimpleNamespace(choices=[
                    SimpleNamespace(message=SimpleNamespace(
                        content="Theo chính sách dự án Alpha [1], mức thưởng nóng là 5 triệu VND cho nhân viên hoàn thành trước hạn."
                    ))
                ])
        # Extraction prompt
        if seq:
            triples = seq.pop(0)
        else:
            triples = []
        return SimpleNamespace(choices=[
            SimpleNamespace(message=SimpleNamespace(content=json.dumps(triples)))
        ])

    client.chat.completions.create.side_effect = create_side_effect
    return client


def run_proof_1(kb, docs_dir, scope):
    print("\n" + "=" * 70)
    print("PROMPT PROOF 1: Staged upload -> Approve -> Chat cites without manual build")
    print("=" * 70)

    # 1. Stage upload for a new policy document
    doc_filename = "alpha_award_policy.md"
    doc_content = (
        "# Chính sách Thưởng Alpha\n\n"
        "Nhân viên hoàn thành dự án Alpha trước thời hạn được nhận thưởng nóng 5 triệu VND.\n"
        "Quyết định khen thưởng do Giám đốc ký duyệt.\n"
    ).encode("utf-8")

    staged = stage_upload(doc_filename, doc_content)
    pkg_path = staged["package"]
    print(f"  [1.1] Staged upload created: {doc_filename} (status: {staged['status']})")

    # Configure mock extractor for approval
    kb.client = mock_llm_client([
        [
            {
                "source": "Thưởng Alpha",
                "source_label": "Benefit",
                "relation": "APPLIES_TO",
                "target": "Nhân viên Alpha",
                "target_label": "Role",
                "evidence": "Nhân viên hoàn thành dự án Alpha trước thời hạn được nhận thưởng nóng 5 triệu VND.",
                "qualifiers": {"amount": "5 triệu VND"}
            }
        ]
    ])

    # 2. Approve upload - this must automatically publish to Neo4j AND rebuild/synchronize index
    before_state = Neo4jStore.state(scope=scope)
    print(f"  [1.2] Prior Neo4j state: rev={before_state['revision']}, gen={before_state['generation'][:8]}")

    approve_result = approve_upload(kb, pkg_path, reviewer="HR Manager Pilot")
    print(f"  [1.3] Upload approved: {approve_result['filename']}, facts={approve_result['facts']}, rev={approve_result['graph_revision']}")

    # 3. Verify semantic index was synchronized automatically (no manual script run!)
    after_state = Neo4jStore.state(scope=scope)
    pointer = IndexRegistry.get_current_pointer(scope)
    assert pointer is not None, "Pointer must exist after approve_upload"
    assert pointer["generation"] == after_state["generation"], (
        f"Pointer generation {pointer['generation']} must match graph {after_state['generation']}"
    )
    print(f"  [1.4] Auto-sync verified: pointer generation {pointer['generation'][:8]} matches Neo4j generation {after_state['generation'][:8]}")

    # 4. Verify chat query retrieves and cites the new document
    with patch("app.main.kb", return_value=kb):
        client = TestClient(app)
        chat_resp = client.post("/api/chat", json={"message": "Mức thưởng nóng dự án Alpha là bao nhiêu?"})
        assert chat_resp.status_code == 200, f"Expected 200, got {chat_resp.status_code}: {chat_resp.text}"
        data = chat_resp.json()
        print(f"  [1.5] Chat response status: {chat_resp.status_code}")
        print(f"        Answer: {data.get('answer')}")
        print(f"        Used context: {data.get('retrieval', {}).get('used_context')}")
        sources = data.get("sources", [])
        assert len(sources) > 0, "Expected at least 1 citation source"
        assert any("alpha" in s.get("source", "").lower() or "alpha" in s.get("title", "").lower() for s in sources), (
            f"Expected alpha policy citation, got {sources}"
        )
        print(f"        Cited source: {sources[0].get('source')} - {sources[0].get('citation')}")

    # 5. Verify ingest without changes skips rebuild
    stats_before = kb.stats()
    ingest_res = kb.ingest(reset=False)
    stats_after = kb.stats()
    assert ingest_res.get("changed_documents", 0) == 0, f"Expected 0 changed docs, got {ingest_res.get('changed_documents')}"
    assert not stats_after.get("graph_requires_reindex"), "Graph should not require reindexing after clean ingest"
    assert stats_before.get("generation") == stats_after.get("generation"), "Graph generation should be unchanged"
    print(f"  [1.6] Ingest unchanged documents test: changed_documents=0, reindex_required={stats_after.get('graph_requires_reindex', False)} (skipped rebuild)")
    print("  -> PROOF 1 PASSED: Document update flow synchronized and verified!")


def run_proof_2(kb, scope):
    print("\n" + "=" * 70)
    print("PROMPT PROOF 2: BFS discovers evidence on Page 2+ at same depth")
    print("=" * 70)

    # Construct an entity with 12 facts.
    # Page limit is 5. Facts 1-5 are generic. Fact 7 (on page 2) contains unique evidence.
    hub_ent = entity("Employee Welfare Fund", "Benefit")
    hub_props = entity_properties(hub_ent)
    hub_id = hub_props["entity_id"]

    facts = []
    chunks = []
    target_evidence = "Emergency relief grant of 10 million VND is disbursed upon approved medical hospitalization."
    
    # 1 document, 12 facts attached to hub_id
    doc_id = stable_id(scope, "welfare.md", "1")
    for i in range(1, 13):
        chunk_id = stable_id(scope, "welfare.md", f"c{i}")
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
            "id": 1000 + i,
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
            "source_sha256": "fake_sha_welfare",
            "metadata_fingerprint": "fake_fp_welfare",
        }],
        "chunks": chunks,
        "entities": all_entities,
        "facts": facts,
    }
    add_missing_passages(payload)

    pub = Neo4jStore.publish(payload, reset=False)
    print(f"  [2.1] Published graph with 12 facts on hub entity (revision: {pub['revision']})")

    # Build semantic index
    from scripts.build_semantic_graph_index import build_semantic_index
    build_semantic_index(scope=scope)

    # Configure retrieval coordinator with per_entity_limit=5
    # Total candidates allowed = 50, per_entity_limit = 5.
    # To reach Fact 7, BFS must paginate (Page 1: facts 1-5, Page 2: facts 6-10).
    coord = GraphRetrievalCoordinator(
        config=RetrievalConfig.from_settings(
            strategy="embedding_bfs",
            max_candidates_per_entity=5,
            semantic_candidate_limit=2,
            result_limit=15,
            max_elapsed_ms=10000,
        ),
        scope=scope,
    )

    result = coord.retrieve("Employee Welfare Fund")
    print(f"  [2.2] Retrieved total facts: {len(result.facts)}")
    print(f"        Admitted facts: {len(result.selected_facts)}")
    print(f"        Stop reason: {result.trace.get('stop_reason')}")
    print(f"        Partially explored entities: {result.trace.get('partially_explored_entities')}")
    print(f"        Fully explored entities: {len(result.trace.get('fully_explored_entities', []))}")

    # Check that Fact 7 (Emergency Relief) was retrieved
    target_facts = [f for f in result.facts if "emergency relief grant" in f.evidence.lower()]
    assert len(target_facts) > 0, "Target fact on page 2 (clause 7) was not discovered!"

    # Verify that depth remained 1 for the second page (did not increment to depth 2)
    target_fact = target_facts[0]
    print(f"  [2.3] Target fact discovery depth: business_depth={target_fact.business_depth} (re-queued at same depth)")
    assert target_fact.business_depth == 1, f"Expected business_depth=1 for page 2, got {target_fact.business_depth}"

    # Verify BFS turns: multiple calls to batch_adjacency on the same entity
    adj_queries = [q for q in result.trace.get("queries_executed", []) if q.get("type") == "batch_adjacency"]
    print(f"  [2.4] Adjacency pagination queries: {len(adj_queries)} pages fetched")
    assert len(adj_queries) >= 2, f"Expected at least 2 pages fetched, got {len(adj_queries)}"

    print("  -> PROOF 2 PASSED: BFS pagination discovered page 2 evidence at depth 1 without premature exhaustion!")


def run_proof_3(kb, scope):
    print("\n" + "=" * 70)
    print("PROMPT PROOF 3: Dependency errors return HTTP 503 and auto-recover")
    print("=" * 70)

    with patch("app.main.kb", return_value=kb):
        client = TestClient(app)

        # 3.1 Normal query returns 200
        r_healthy = client.get("/api/health")
        print(f"  [3.1] Health before fault: status={r_healthy.status_code}, graph_store={r_healthy.json().get('graph_store')}")
        assert r_healthy.status_code == 200

        # 3.2 Invalidate semantic index to simulate missing/stale index
        pointer_path = IndexRegistry.get_index_dir(scope) / "current.json"
        saved_pointer = pointer_path.read_text(encoding="utf-8") if pointer_path.exists() else None

        # Point to an invalid stale generation
        invalid_pointer = {"generation": "stale_generation_9999", "build_id": "build_stale_9999", "timestamp": time.time()}
        pointer_path.write_text(json.dumps(invalid_pointer), encoding="utf-8")

        # Disable on-demand recovery temporarily to verify 503 per contract
        with patch.object(settings, "auto_recover_index", False):
            # /api/chat with broken dependency
            chat_err = client.post("/api/chat", json={"message": "Mức thưởng nóng dự án Alpha là bao nhiêu?"})
            print(f"  [3.2] Chat with stale index (no auto-recover): HTTP {chat_err.status_code}, body={chat_err.json()}")
            assert chat_err.status_code == 503, f"Expected 503, got {chat_err.status_code}"
            assert chat_err.json().get("code") == "graph_unavailable"

            # /api/graph/search with broken dependency
            search_err = client.get("/api/graph/search?q=Alpha")
            print(f"  [3.3] Graph search with stale index: HTTP {search_err.status_code}, body={search_err.json()}")
            assert search_err.status_code == 503, f"Expected 503, got {search_err.status_code}"

        # 3.3 Test auto-recovery
        # With auto-recovery enabled (default), calling /api/chat auto-heals the stale index
        print("  [3.4] Testing auto-recovery...")
        chat_recovered = client.post("/api/chat", json={"message": "Mức thưởng nóng dự án Alpha là bao nhiêu?"})
        print(f"        Chat after auto-recovery: HTTP {chat_recovered.status_code}, used_context={chat_recovered.json().get('retrieval', {}).get('used_context')}")
        assert chat_recovered.status_code == 200, f"Expected 200 after recovery, got {chat_recovered.status_code}"

        # 3.4 Also test recovery via recover_uploads()
        recover_uploads()
        recheck_pointer = IndexRegistry.get_current_pointer(scope)
        curr_gen = Neo4jStore.state(scope=scope)["generation"]
        assert recheck_pointer["generation"] == curr_gen, "Index pointer was not restored to match graph generation"
        print(f"  [3.5] recover_uploads() validated: pointer {recheck_pointer['generation'][:8]} matches {curr_gen[:8]}")

        print("  -> PROOF 3 PASSED: Dependency faults cleanly return HTTP 503 and auto-heal to 200!")


def main():
    print("=" * 70)
    print("STARTING END-TO-END PILOT VERIFICATION")
    print("=" * 70)

    temp_dir = tempfile.TemporaryDirectory()
    root_path = Path(temp_dir.name)
    docs_dir = root_path / "documents"
    docs_dir.mkdir(parents=True, exist_ok=True)
    scope = f"pilot-verify-{uuid4().hex[:8]}"

    print(f"Test scope: {scope}")
    print(f"Data root:  {root_path}")
    print(f"Documents:  {docs_dir}")

    # Patch settings to run in isolated scope
    patcher = patch.multiple(
        settings,
        neo4j_scope=scope,
        data_dir=root_path,
        documents_dir=docs_dir,
        graph_bfs_enabled=True,
    )
    patcher.start()

    try:
        # Initialize schema and baseline scope
        Neo4jStore.ensure_schema()
        kb = HRKnowledgeBase.__new__(HRKnowledgeBase)
        kb.client = mock_llm_client()

        # Seed minimal baseline in test scope
        (docs_dir / "baseline.md").write_text("# Baseline HR\nEmployees must comply with HR regulations.", encoding="utf-8")
        (docs_dir / "metadata.json").write_text(json.dumps({
            "baseline.md": {"status": "approved", "approved_by": "System Admin"}
        }), encoding="utf-8")
        kb.ingest()

        # Execute Proof 1
        run_proof_1(kb, docs_dir, scope)

        # Execute Proof 2
        run_proof_2(kb, scope)

        # Execute Proof 3
        run_proof_3(kb, scope)

        print("\n" + "=" * 70)
        print("ALL 3 PILOT PROOFS SUCCESSFULLY VERIFIED!")
        print("=" * 70)

    finally:
        # Clean up isolated test scope in Neo4j
        try:
            Neo4jStore.write(lambda tx: tx.run("MATCH (n:HRGraphV2 {scope:$scope}) DETACH DELETE n", scope=scope).consume())
            GraphSearch.clear()
        except Exception as e:
            print(f"Scope cleanup warning: {e}")
        patcher.stop()
        temp_dir.cleanup()


if __name__ == "__main__":
    main()
