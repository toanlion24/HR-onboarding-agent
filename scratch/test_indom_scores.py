import sys
sys.path.insert(0, '.')
sys.stdout.reconfigure(encoding='utf-8')
from app.config import settings
from app.rag.embeddings import get_embedding_backend
from app.rag.semantic_index import IndexRegistry
import json

backend = get_embedding_backend()
backend._ensure_loaded()
index = IndexRegistry.load_current(settings.neo4j_scope, backend=backend)

with open('data/artifacts_embedding_bfs_retrieval_20261103/cases_frozen.json', 'r', encoding='utf-8') as f:
    cases = json.load(f)

indom = [c for c in cases if c['category'] in ('vietnamese_paraphrase', 'english_paraphrase', 'direct_control')][:20]
print('=== In-Domain Top Scores ===')
for c in indom:
    q = c['question']
    q_vec = backend.encode_queries([q])[0]
    e_matches = index.search_entities(q_vec, top_k=1)
    f_matches = index.search_facts(q_vec, top_k=1)
    e_top = e_matches[0][0] if e_matches else 0.0
    f_top = f_matches[0][0] if f_matches else 0.0
    top = max(e_top, f_top)
    print(f"{c['id']}: top={top:.4f} (e={e_top:.4f}, f={f_top:.4f}) | {q[:45]}")
