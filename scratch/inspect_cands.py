import sys
sys.path.insert(0, ".")
import time
from app.config import settings
settings.neo4j_uri = 'bolt://127.0.0.1:7688'
from app.rag.embeddings import get_embedding_backend
from app.rag.semantic_index import IndexRegistry
from app.rag.semantic_linking import get_semantic_candidates, hydrate_semantic_candidates, get_ambiguous_document_sources
from app.rag.neo4j_store import Neo4jStore

backend = get_embedding_backend()
backend._ensure_loaded()
index = IndexRegistry.load_current(settings.neo4j_scope, backend=backend)

q = "Hạn mức vay vé mùa là bao nhiêu và cách thức hoàn trả qua lương như thế nào?"
cands, trace = get_semantic_candidates(q, index, backend, limit=20, mode="entity_and_fact")
print("Candidates count:", len(cands))
for c in cands:
    print(c.kind, c.identity, c.score, c.metadata.get('name') or c.metadata.get('source_doc'))

def do_tx(tx):
    ambiguous = get_ambiguous_document_sources(tx, scope=settings.neo4j_scope, status='approved', as_of='2026-11-03')
    print("Ambiguous sources:", ambiguous)
    entity_cands = [c for c in cands if c.kind == 'entity']
    fact_cands = [c for c in cands if c.kind == 'fact']
    print(f"Candidates: {len(entity_cands)} entities, {len(fact_cands)} facts")
    
    t0 = time.monotonic()
    hydrated, h_trace = hydrate_semantic_candidates(cands, tx, scope=settings.neo4j_scope, status='approved', as_of='2026-11-03', ambiguous_sources=ambiguous)
    print(f"Hydrated {len(hydrated)} facts in {round((time.monotonic()-t0)*1000, 2)} ms: {h_trace}")
    return hydrated

res = Neo4jStore.read(do_tx, timeout=30.0)
print("Total hydrated:", len(res))
