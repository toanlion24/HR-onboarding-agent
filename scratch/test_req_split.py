import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.rag.embeddings import get_embedding_backend
from app.rag.graph_retrieval import GraphRetrievalCoordinator
from app.rag.retrieval_plan import Requirement
from app.config import settings

if "neo4j:" in settings.neo4j_uri or "127.0.0.1" in settings.neo4j_uri:
    settings.neo4j_uri = "bolt://127.0.0.1:7688"

backend = get_embedding_backend()
backend._ensure_loaded()
coord = GraphRetrievalCoordinator(backend=backend)

reqs = [
    Requirement("r1", "Nhân viên được nghỉ bao nhiêu ngày phép một năm"),
    Requirement("r2", "khung giờ làm việc cốt lõi là mấy giờ")
]

res = coord.retrieve(reqs, strategy="embedding_bfs")
docs = {f.source_doc for f in res.selected_facts}
print("Retrieved docs:", docs)
print("Context length:", len(res.context))
for i, f in enumerate(res.selected_facts, 1):
    print(f"{i}. [{f.source_doc}] {f.evidence[:60]}")
