import os
import sys
os.environ["NEO4J_URI"] = "bolt://localhost:7688"
sys.path.insert(0, ".")
from app.rag.neo4j_store import Neo4jStore
from app.rag.graph_search import GraphSearch

print("Running refresh_entities(apply=True)...")
res_entities = Neo4jStore.refresh_entities(apply=True)
print(f"Entities refresh result: {res_entities}")

print("Running refresh_document_aliases(apply=True)...")
res_docs = Neo4jStore.refresh_document_aliases(apply=True)
print(f"Document aliases refresh result: {res_docs}")

GraphSearch.clear()
state = Neo4jStore.state()
print(f"Current Neo4j Revision: {state['revision']}, Generation: {state['generation']}")
