"""Preview/apply scoped Neo4j metadata or alias changes; no extraction calls."""
import argparse
import json
from app.rag.loaders import DocumentLoader
from app.rag.neo4j_store import Neo4jStore
from scripts.backup_graph import backup


def update(kind, apply=False):
    manifest = DocumentLoader.load_entity_metadata_manifest() if kind=='metadata' else None
    Neo4jStore.state()
    path = backup() if apply else None
    result = Neo4jStore.refresh_entities(manifest,apply)
    return {**result,'graph_store':'neo4j','backup':path}


def main(kind):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply',action='store_true')
    args = parser.parse_args()
    try:
        print(json.dumps(update(kind,args.apply),ensure_ascii=False,indent=2))
    finally:
        Neo4jStore.close()
