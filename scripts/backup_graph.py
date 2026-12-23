"""Export the active Neo4j scope, without modifying the graph."""
import json
from datetime import datetime, timezone
from app.config import settings
from app.rag.neo4j_store import Neo4jStore


def backup():
    folder = settings.data_dir/'backups'
    folder.mkdir(parents=True,exist_ok=True)
    path = folder/('neo4j_'+datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f')+'.json')
    path.write_text(json.dumps(Neo4jStore.export(),ensure_ascii=False),encoding='utf-8')
    return str(path)


if __name__=='__main__':
    try:
        print(backup())
    finally:
        Neo4jStore.close()
