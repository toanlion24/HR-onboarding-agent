import sys
sys.path.insert(0, ".")
import time
from app.config import settings
settings.neo4j_uri = 'bolt://127.0.0.1:7688'
from app.rag.graph_retrieval import GraphRetrievalCoordinator
from app.rag.embeddings import get_embedding_backend

backend = get_embedding_backend()
backend._ensure_loaded()
print('Backend loaded successfully')

coord = GraphRetrievalCoordinator(backend=backend)
t0 = time.monotonic()
res = coord.retrieve('Hạn mức vay vé mùa là bao nhiêu và cách thức hoàn trả qua lương như thế nào?', strategy='embedding_bfs')
print('Retrieved in', round((time.monotonic() - t0)*1000, 2), 'ms')
print('Candidates:', len(res.facts), 'Selected:', len(res.selected_facts))
print('Sources:', [s['source'] for s in res.sources])
print('Trace depth:', res.trace.get('depth_reached'), 'stop:', res.trace.get('stop_reason'))
print('Context sample:\n', res.context[:300])
