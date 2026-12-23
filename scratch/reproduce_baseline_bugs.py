"""Reproduction of baseline bugs:
Bug 1: After Neo4j graph is published, old index is rejected (generation mismatch), leaving retrieval unavailable.
Bug 2: Entity has facts on page 2, but BFS does not re-queue at same depth and reports 'frontier_exhausted'.
"""
import sys
import os
from pathlib import Path

# Add project root
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import unittest
import numpy as np
from unittest.mock import Mock, patch
from app.config import settings
from app.rag.graph_retrieval import (
    GraphRetrievalCoordinator,
    RetrievalConfig,
    RetrievalUnavailable,
    RetrievedEvidence,
)
from app.rag.neo4j_store import Neo4jStore, GraphUnavailable
from app.rag.semantic_index import IndexRegistry, StaleIndexError
from app.rag.retrieval_plan import Requirement
from app.rag.models import GraphFact

def make_mock_backend():
    backend = Mock()
    backend.model_name = settings.graph_embedding_model
    backend.revision = settings.graph_embedding_revision
    backend.dimension = 768
    backend.max_tokens = 512
    backend.prefix_query = "query: "
    backend.prefix_passage = "passage: "
    backend.pooling = "mean"
    backend.normalization = "l2"
    backend.encode_queries.return_value = np.zeros((1, 768), dtype=np.float32)
    backend.encode_passages.return_value = np.zeros((1, 768), dtype=np.float32)
    return backend

def reproduce_bug1():
    print("\n=== REPRODUCING BUG 1: Publish graph causes index generation mismatch ===")
    scope = "hr-test-repro-bug1"
    
    # Simulate Neo4j having published state with generation gen_1
    gen_1 = "generation_alpha_111"
    gen_2 = "generation_beta_222"
    
    backend = make_mock_backend()
    
    # Case: current.json on disk has gen_1
    # But Neo4j state was updated to gen_2 by a publish
    with patch.object(Neo4jStore, "state", return_value={"ready": True, "generation": gen_2, "revision": 2}):
        with patch.object(IndexRegistry, "get_current_pointer", return_value={"build_id": "b1", "generation": gen_1, "scope": scope}):
            with patch.object(IndexRegistry, "load_build") as mock_load_build:
                mock_idx = Mock()
                mock_idx.generation = gen_1
                mock_idx.manifest = Mock(model_name=settings.graph_embedding_model, model_revision=settings.graph_embedding_revision, dimension=768, prefix_query="query: ", prefix_passage="passage: ", pooling="mean", normalization="l2", text_builder_version=1)
                mock_load_build.return_value = mock_idx
                
                coord = GraphRetrievalCoordinator(scope=scope, backend=backend, config=RetrievalConfig(strategy="embedding_bfs", max_elapsed_ms=30000))
                try:
                    coord.retrieve("pension")
                    print("ERROR: Bug 1 NOT reproduced! Expected RetrievalUnavailable.")
                    return False
                except RetrievalUnavailable as e:
                    print(f"SUCCESS: Bug 1 reproduced! Caught RetrievalUnavailable: {e}")
                    assert "StaleIndexError" in str(e) or "does not match graph generation" in str(e) or "No active semantic index" in str(e)
                    return True

def reproduce_bug2():
    print("\n=== REPRODUCING BUG 2: Entity has facts on page 2, BFS reports frontier_exhausted ===")
    scope = "hr-test-repro-bug2"
    backend = make_mock_backend()
    
    coord = GraphRetrievalCoordinator(
        scope=scope,
        backend=backend,
        config=RetrievalConfig(
            strategy="embedding_bfs",
            max_business_depth=2,
            max_candidates_per_entity=5,
            max_total_candidates=50,
            max_adjacency_calls=4,
            max_elapsed_ms=30000,
        )
    )
    
    # Mock Neo4j and candidates
    with patch.object(Neo4jStore, "state", return_value={"ready": True, "generation": "gen_bug2", "revision": 1}):
        with patch.object(IndexRegistry, "load_current") as mock_load_current:
            mock_idx = Mock()
            mock_idx.generation = "gen_bug2"
            mock_idx.manifest = Mock(model_name=settings.graph_embedding_model, model_revision=settings.graph_embedding_revision, dimension=768, prefix_query="query: ", prefix_passage="passage: ", pooling="mean", normalization="l2", text_builder_version=1)
            mock_load_current.return_value = mock_idx
            
            with patch("app.rag.graph_retrieval.get_semantic_candidates") as mock_cands:
                # Return 1 entity candidate: 'ent_1'
                mock_cand = Mock(kind="entity", identity="ent_1", score=0.9, text="Pension Policy")
                mock_cands.return_value = ([mock_cand], {})
                
                with patch("app.rag.graph_retrieval.hydrate_semantic_candidates") as mock_hydrate:
                    mock_hydrate.return_value = ([], {"hydrated_facts": 0, "hydrated_entities": 1})
                    
                    # Mock Neo4jStore.read for BATCH_ENTITY_ADJACENCY
                    bfs_calls = 0
                    def mock_read(tx_fn, timeout=None):
                        nonlocal bfs_calls
                        mock_tx = Mock()
                        # Simulate return of 5 facts, total_entity_facts = 15
                        # So there are remaining facts!
                        rows = []
                        offset = bfs_calls * 5
                        for i in range(offset + 1, offset + 6):
                            rows.append({
                                "row": {
                                    "id": i, "source_node": "Pension Policy", "relation": "PROVIDES",
                                    "target_node": f"Term {i}", "source_doc": "pension.md",
                                    "evidence": f"Pension provides benefit {i}", "chunk_id": "c1",
                                    "document_id": "d1", "version": "1.0", "status": "approved"
                                },
                                "s_id": "ent_1", "s_name": "Pension Policy", "s_kind": "Policy", "s_metadata": "{}",
                                "t_id": f"val_{i}", "t_name": f"Term {i}", "t_kind": "Value", "t_metadata": "{}",
                                "chunk_context": "Pension context", "direction": "forward",
                                "seed_entity_id": "ent_1",
                                "total_entity_facts": 15
                            })
                        mock_tx.run.return_value.data.return_value = rows
                        # If this is BFS tx, increment bfs_calls
                        if "entity_ids" in getattr(tx_fn, "__name__", "") or tx_fn.__name__ == "_bfs_tx":
                            bfs_calls += 1
                        tx_fn(mock_tx)
                    
                    with patch.object(Neo4jStore, "read", side_effect=mock_read):
                        with patch("app.rag.graph_retrieval.get_ambiguous_document_sources", return_value=[]):
                            result = coord.retrieve("What does pension provide?")
                            
                            trace = result.trace
                            print(f"BFS call count: {bfs_calls}")
                            print(f"Stop reason: {trace.get('stop_reason')}")
                            print(f"Partially explored: {trace.get('partially_explored_entities')}")
                            print(f"Total candidates retrieved: {trace.get('candidates_count')}")
                            print(f"Turns: {len(trace.get('turns', []))}")
                            for t in trace.get('turns', []):
                                print("  Turn:", t)
                            
                            if bfs_calls == 1 and trace.get('stop_reason') == 'frontier_exhausted' and 'ent_1' in trace.get('partially_explored_entities', []):
                                print("SUCCESS: Bug 2 reproduced! Entity has facts on page 2 (total 15), but BFS made only 1 call and stopped with stop_reason='frontier_exhausted'.")
                                return True
                            else:
                                print(f"NOTE: Behavior was bfs_calls={bfs_calls}, stop_reason={trace.get('stop_reason')}")
                                return False

if __name__ == "__main__":
    b1 = reproduce_bug1()
    b2 = reproduce_bug2()
    print(f"\nSummary: Bug 1 reproduced: {b1}, Bug 2 reproduced: {b2}")
