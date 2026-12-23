import json
import sys
from pathlib import Path
import numpy as np

sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.rag.embeddings import get_embedding_backend
from app.rag.semantic_index import IndexRegistry
from app.rag.semantic_linking import get_semantic_candidates, hydrate_semantic_candidates
from app.rag.neo4j_store import Neo4jStore
from app.config import settings

if "neo4j:" in settings.neo4j_uri or "127.0.0.1" in settings.neo4j_uri:
    settings.neo4j_uri = "bolt://127.0.0.1:7688"

backend = get_embedding_backend()
backend._ensure_loaded()
idx = IndexRegistry.load_current(scope='hr-onboarding-agent')

with open('data/artifacts_embedding_bfs_retrieval_20261103/cases_frozen.json', 'r', encoding='utf-8') as f:
    cases = json.load(f)

test_cases = [c for c in cases if c['category'] in ('out_of_domain', 'direct_control')]

for c in test_cases[:6]:
    q = c['question']
    q_vec = backend.encode_queries([q])[0]
    cands, _ = get_semantic_candidates(q, idx, backend, limit=5, score_threshold=0.60)
    
    # Hydrate facts
    res_facts = []
    def _read_tx(tx):
        facts, _ = hydrate_semantic_candidates(cands, tx, scope='hr-onboarding-agent', status='approved', as_of='2026-11-03', ambiguous_sources=[])
        res_facts.extend(facts)
    Neo4jStore.read(_read_tx, timeout=5.0)
    
    print(f"\n--- Case {c['id']} ({c['category']}): {q[:50]} ---")
    for f in res_facts[:3]:
        # Encode evidence text
        ev_text = f.evidence or ""
        ev_vec = backend.encode_passages([ev_text])[0]
        sim = float(np.dot(q_vec, ev_vec))
        print(f"  Fact doc={f.source_doc} sim_with_evidence={sim:.4f}")
        print(f"    evidence: {ev_text[:80]}...")
