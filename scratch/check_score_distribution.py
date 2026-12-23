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

scores_by_cat = {}
for c in cases:
    cat = c['category']
    q = c['question']
    cands, _ = get_semantic_candidates(q, idx, backend, limit=5, score_threshold=0.60)
    top_score = max((cand.score for cand in cands), default=0.0)
    scores_by_cat.setdefault(cat, []).append((c['id'], top_score, q))

for cat, items in scores_by_cat.items():
    scs = [s[1] for s in items]
    print(f"Category: {cat:20s} count={len(items):2d} min={min(scs):.4f} avg={sum(scs)/len(scs):.4f} max={max(scs):.4f}")
    if cat != 'out_of_domain':
        low = [s for s in items if s[1] < 0.83]
        if low:
            print(f"  Cases with score < 0.83 in {cat}:")
            for cid, score, q in low:
                print(f"    {cid}: score={score:.4f} | {q[:60]}")
