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

in_domain = [
    'What is the maximum limit for Cycle to work scheme?',
    'How do I request a season ticket loan?',
    'What is the probation period length at Made Tech?',
]
for q in in_domain:
    cands, _ = get_semantic_candidates(q, idx, backend, limit=5, score_threshold=0.60)
    top_score = max((c.score for c in cands), default=0.0)
    print(f"In-domain: top={top_score:.4f} | {q}")
    for c in cands[:2]:
        name = c.metadata.get("name") or c.metadata.get("source_doc")
        print(f"   kind={c.kind}, score={c.score:.4f}, name={name}")
