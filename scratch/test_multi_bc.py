import sys
sys.path.insert(0, '.')
sys.stdout.reconfigure(encoding='utf-8')
from app.config import settings
settings.neo4j_uri = 'bolt://127.0.0.1:7688'
from app.rag.embeddings import get_embedding_backend
from app.rag.graph_retrieval import GraphRetrievalCoordinator
import numpy as np

backend = get_embedding_backend()
backend._ensure_loaded()
coord = GraphRetrievalCoordinator(backend=backend)

q = "Hạn mức vay vé mùa là bao nhiêu và cách thức hoàn trả qua lương như thế nào?"
res_b = coord.retrieve(q, strategy="embedding_only")
res_c = coord.retrieve(q, strategy="embedding_bfs")

print("=== Strategy B ===")
print("Selected facts:", len(res_b.selected_facts))
for f in res_b.selected_facts[:5]:
    print(f"depth={f.business_depth} | {f.source_doc} | {f.evidence[:60]}")

print("\n=== Strategy C ===")
print("Selected facts:", len(res_c.selected_facts))
for f in res_c.selected_facts[:5]:
    print(f"depth={f.business_depth} | {f.source_doc} | {f.evidence[:60]}")
