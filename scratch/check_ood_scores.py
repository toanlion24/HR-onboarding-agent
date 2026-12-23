import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.rag.embeddings import get_embedding_backend
from app.rag.semantic_index import IndexRegistry
from app.rag.semantic_linking import get_semantic_candidates

backend = get_embedding_backend()
backend._ensure_loaded()
idx = IndexRegistry.load_current(scope='hr-onboarding-agent')

with open('data/artifacts_embedding_bfs_retrieval_20261103/cases_frozen.json', 'r', encoding='utf-8') as f:
    cases = json.load(f)

ood_cases = [c for c in cases if c['category'] == 'out_of_domain']
print(f'Total OOD cases: {len(ood_cases)}')

for c in ood_cases:
    q = c['question']
    cands, trace = get_semantic_candidates(q, idx, backend, limit=10, score_threshold=0.60)
    top_score = max((cand.score for cand in cands), default=0.0)
    print(f"Case {c['id']}: top={top_score:.4f}, cands={len(cands)} | Q: {q[:50]}")
    for cand in cands[:2]:
        name = cand.metadata.get('name') or cand.metadata.get('source_doc')
        print(f"   kind={cand.kind}, score={cand.score:.4f}, id={cand.identity}, name={name}")
