"""Incremental, content-addressed reindex using the same pipeline as API jobs."""
import json
from app.config import settings
from app.rag.service import HRKnowledgeBase
from app.rag.ingestion import write_json
from app.rag.neo4j_store import Neo4jStore


def main():
    kb=HRKnowledgeBase()
    try:
        result=kb.ingest(reset=True)
        write_json(settings.data_dir/'graph_ingest_result.json',result)
        print(json.dumps(result,ensure_ascii=False),flush=True)
    finally:
        kb.client.close()
        if kb.fallback_client:kb.fallback_client.close()
        Neo4jStore.close()


if __name__=='__main__':main()
