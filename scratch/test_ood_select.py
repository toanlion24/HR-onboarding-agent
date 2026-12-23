import sys
sys.path.insert(0, '.')
sys.stdout.reconfigure(encoding='utf-8')
from app.config import settings
settings.neo4j_uri = 'bolt://127.0.0.1:7688'
from app.rag.embeddings import get_embedding_backend
from app.rag.graph_retrieval import GraphRetrievalCoordinator
from app.rag.evidence_selection import select_passages, build_context
import json

backend = get_embedding_backend()
backend._ensure_loaded()
coord = GraphRetrievalCoordinator(backend=backend)

with open('data/artifacts_embedding_bfs_retrieval_20261103/cases_frozen.json', 'r', encoding='utf-8') as f:
    cases = json.load(f)

oods = [c for c in cases if c['category'] == 'out_of_domain']
print('=== Testing select_passages on 15 OOD cases ===')
for o in oods:
    q = o['question']
    res = coord.retrieve(q, strategy='embedding_bfs')
    passages, _ = select_passages(res.selected_facts, q)
    ctx, _ = build_context(res.selected_facts, q)
    print(f"{o['id']}: passages={len(passages)}, ctx_len={len(ctx)} | {q[:45]}")
