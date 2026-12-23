"""Retired automatic migration: generate a read-only review queue instead.

Type-compatible relations are not semantic approval. This command deliberately
has no --apply option; reviewed changes require a separately checked migration.
"""
from scripts.review_approved_facts import cli
from app.rag.neo4j_store import Neo4jStore


if __name__=='__main__':
    try:cli()
    finally:Neo4jStore.close()
