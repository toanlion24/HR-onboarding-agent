"""Legacy path; automatic semantic approval has been disabled."""
if __name__=='__main__':
    from scripts.review_approved_facts import cli
    from app.rag.neo4j_store import Neo4jStore
    try:cli()
    finally:Neo4jStore.close()
