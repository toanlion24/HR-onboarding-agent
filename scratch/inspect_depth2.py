import sys
sys.path.insert(0, '.')
sys.stdout.reconfigure(encoding='utf-8')
from app.config import settings
settings.neo4j_uri = 'bolt://127.0.0.1:7688'
from app.rag.embeddings import get_embedding_backend
from app.rag.graph_retrieval import GraphRetrievalCoordinator

backend = get_embedding_backend()
backend._ensure_loaded()
coord = GraphRetrievalCoordinator(backend=backend)

q = "Hạn mức vay vé mùa là bao nhiêu và cách thức hoàn trả qua lương như thế nào?"
res = coord.retrieve(q, strategy="embedding_bfs")

print("All candidates count:", len(res.facts))
d0 = [f for f in res.facts if f.business_depth == 0]
d1 = [f for f in res.facts if f.business_depth == 1]
d2 = [f for f in res.facts if f.business_depth == 2]
print(f"Counts: depth 0 = {len(d0)}, depth 1 = {len(d1)}, depth 2 = {len(d2)}")

print("\nSample depth 2 facts:")
for f in d2[:10]:
    print(f"[{f.fact_id}] ({f.source_node}) --[{f.relation}]--> ({f.target_node}) | {f.evidence[:60]}")
