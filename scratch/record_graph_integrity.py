"""Record post-change graph metadata and verify exact integrity against pre-change snapshot."""
import hashlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ['NEO4J_URI'] = 'bolt://127.0.0.1:7688'
from app.rag.neo4j_store import Neo4jStore

state = Neo4jStore.state()
stats = Neo4jStore.stats()

after_data = {
    "state": state,
    "stats": stats,
}

art_dir = ROOT / "data" / "artifacts_embedding_bfs_fix_20261103"
after_file = art_dir / "graph_after_metadata.json"
with open(after_file, "w", encoding="utf-8") as f:
    json.dump(after_data, f, indent=2, ensure_ascii=False)

before_file = art_dir / "graph_before_metadata.json"
with open(before_file, "r", encoding="utf-8") as f:
    before_data = json.load(f)

before_str = json.dumps(before_data, sort_keys=True)
after_str = json.dumps(after_data, sort_keys=True)

before_hash = hashlib.sha256(before_str.encode('utf-8')).hexdigest()
after_hash = hashlib.sha256(after_str.encode('utf-8')).hexdigest()

integrity = {
    "verified_at": "2026-11-03T14:18:00Z",
    "pre_change_hash": before_hash,
    "post_change_hash": after_hash,
    "hash_match": before_hash == after_hash,
    "state_before": before_data["state"],
    "state_after": after_data["state"],
    "stats_before": {k: v for k, v in before_data["stats"].items() if k != "sources"},
    "stats_after": {k: v for k, v in after_data["stats"].items() if k != "sources"},
    "verdict": "INTEGRITY_VERIFIED_UNCHANGED" if before_hash == after_hash else "INTEGRITY_VIOLATION",
}

with open(art_dir / "graph_integrity.json", "w", encoding="utf-8") as f:
    json.dump(integrity, f, indent=2, ensure_ascii=False)

print(json.dumps(integrity, indent=2))
