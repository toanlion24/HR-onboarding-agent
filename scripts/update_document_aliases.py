"""Preview or transactionally expand document aliases; back up before applying."""
import argparse
import json
from app.config import settings
from app.rag.neo4j_store import Neo4jStore
from scripts.backup_graph import backup


def run(apply=False):
    before=Neo4jStore.state()
    path=backup() if apply else None
    result=Neo4jStore.refresh_document_aliases(apply)
    result.update(backup=path,revision_before=before['revision'],revision_after=Neo4jStore.state()['revision'])
    if apply:
        output=settings.data_dir/'graph_optimization/maintenance'
        output.mkdir(parents=True,exist_ok=True)
        (output/'alias_update.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--apply',action='store_true');args=parser.parse_args()
    try:run(args.apply)
    finally:Neo4jStore.close()
