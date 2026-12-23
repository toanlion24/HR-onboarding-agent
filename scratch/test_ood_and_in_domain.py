import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.rag.embeddings import get_embedding_backend
from app.rag.graph_retrieval import GraphRetrievalCoordinator, RetrievalConfig
from app.rag.evidence_selection import select_passages
from app.config import settings

if "neo4j:" in settings.neo4j_uri or "127.0.0.1" in settings.neo4j_uri:
    settings.neo4j_uri = "bolt://127.0.0.1:7688"

backend = get_embedding_backend()
backend._ensure_loaded()
coord = GraphRetrievalCoordinator(backend=backend)

with open('data/artifacts_embedding_bfs_retrieval_20261103/cases_frozen.json', 'r', encoding='utf-8') as f:
    cases = json.load(f)

print(f"Loaded {len(cases)} cases. Testing select_passages behavior...")

ood_passed = 0
ood_failed = []
in_domain_passed = 0
in_domain_failed = []

for c in cases:
    cid = c['id']
    cat = c['category']
    q = c['question']
    
    res = coord.retrieve(q, strategy="embedding_bfs")
    facts = res.selected_facts
    
    passages, trace = select_passages(facts, q)
    has_passages = len(passages) > 0
    
    if cat == "out_of_domain":
        if not has_passages:
            ood_passed += 1
        else:
            ood_failed.append((cid, q, len(passages), [p.doc for p in passages]))
    else:
        if has_passages:
            in_domain_passed += 1
        else:
            in_domain_failed.append((cid, cat, q, len(facts)))

print(f"OOD correctly rejected: {ood_passed}/15")
if ood_failed:
    print("OOD failed to reject:")
    for item in ood_failed:
        print(" ", item)

print(f"In-domain with passages: {in_domain_passed}/85")
if in_domain_failed:
    print("In-domain without passages:")
    for item in in_domain_failed:
        print(" ", item)
