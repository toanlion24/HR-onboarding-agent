from pathlib import Path

# 1. Update tests/test_retrieval_release_contract.py
p1 = Path("tests/test_retrieval_release_contract.py")
c1 = p1.read_text(encoding="utf-8")
c1 = c1.replace(
    "from app.rag.semantic_linking import HYDRATE_ENTITIES, SemanticCandidate",
    "from app.rag.semantic_linking import HYDRATE_ENTITIES, VALIDATE_ENTITIES, SemanticCandidate",
)
c1 = c1.replace(
    """    def query(cypher, **kw):
        data = []
        if cypher == HYDRATE_ENTITIES:
            data = [a]
        if cypher == BATCH_ENTITY_ADJACENCY:
            data = [a] if 'A' in kw['entity_ids'] else [b]""",
    """    def query(cypher, **kw):
        data = []
        if cypher == VALIDATE_ENTITIES:
            data = [{'entity_id': 'A', 'name': 'A', 'kind': 'Policy'}]
        if cypher == HYDRATE_ENTITIES:
            data = [a]
        if cypher == BATCH_ENTITY_ADJACENCY:
            data = [a] if 'A' in kw['entity_ids'] else [b]""",
)
p1.write_text(c1, encoding="utf-8")
print("Updated test_retrieval_release_contract.py")

# 2. Update tests/test_codex_embedding_bfs_fixes.py
p2 = Path("tests/test_codex_embedding_bfs_fixes.py")
c2 = p2.read_text(encoding="utf-8")
c2 = c2.replace(
    "from app.rag.semantic_linking import SemanticCandidate, HYDRATE_ENTITIES",
    "from app.rag.semantic_linking import SemanticCandidate, HYDRATE_ENTITIES, VALIDATE_ENTITIES",
)
c2 = c2.replace(
    """        def fake_run(cypher, **kwargs):
            res = MagicMock()
            if cypher == HYDRATE_ENTITIES:
                res.data.return_value = [fact_AB]
            elif cypher == BATCH_ENTITY_ADJACENCY:""",
    """        def fake_run(cypher, **kwargs):
            res = MagicMock()
            if cypher == VALIDATE_ENTITIES:
                res.data.return_value = [{'entity_id': 'ent_A', 'name': 'Benefit A', 'kind': 'Benefit'}]
            elif cypher == HYDRATE_ENTITIES:
                res.data.return_value = [fact_AB]
            elif cypher == BATCH_ENTITY_ADJACENCY:""",
)
p2.write_text(c2, encoding="utf-8")
print("Updated test_codex_embedding_bfs_fixes.py")
