"""
Script: inspect_neo4j_docs.py
Inspect documents in Neo4j for the investigated cases.
"""
import os
import sys
from pathlib import Path

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

os.environ["NEO4J_URI"] = "bolt://127.0.0.1:7688"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.rag.neo4j_store import Neo4jStore
from app.rag.graph_search import GraphSearch

docs_to_check = [
    'benefits/lunchers.md',
    'benefits/work_ready.md',
    'guides/compensation/expenses.md',
    'benefits/pension_scheme.md',
    'benefits/taking_holiday.md',
    'guides/welfare/flexible_working.md',
    'benefits/season_ticket_loan.md',
    'benefits/cycle_to_work_scheme.md',
    'benefits/help_to_buy_tech.md',
]

res = Neo4jStore.query(
    "MATCH (d:HRGraphV2:Document {scope:$scope, source:'benefits/flexible_working.md'})-[:CONTAINS]->(c:HRGraphV2:Chunk) "
    "RETURN c.chunk_id AS id, c.content AS content"
)
for r in res:
    print(f"CHUNK: {r.get('id')}")
    print(r.get('content'))
    print("=" * 60)
