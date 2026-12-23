import json
from datetime import datetime, timezone
from pathlib import Path
from app.rag.neo4j_store import Neo4jStore

timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
backup_dir = Path(f"data/backups/before_semantic_migration_{timestamp}")
backup_dir.mkdir(parents=True, exist_ok=True)

print(f"Exporting Neo4j graph to {backup_dir}...")
exported = Neo4jStore.export()
(backup_dir / "graph.json").write_text(json.dumps(exported, ensure_ascii=False, indent=2), encoding="utf-8")

state = Neo4jStore.state()
stats = Neo4jStore.stats()
(backup_dir / "metadata.json").write_text(json.dumps({
    "state": state,
    "stats": stats,
    "timestamp": timestamp,
    "nodes_count": len(exported["nodes"]),
    "relationships_count": len(exported["relationships"]),
}, ensure_ascii=False, indent=2), encoding="utf-8")

print(f"Backup complete! Exported {len(exported['nodes'])} nodes, {len(exported['relationships'])} relationships.")
print(f"Graph Revision: {state['revision']}, Generation: {state['generation']}")
