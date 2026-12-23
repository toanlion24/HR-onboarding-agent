from pathlib import Path

p = Path("tests/test_stage3_bfs_budget_fairness.py")
content = p.read_text(encoding="utf-8")

target = """        tx = MagicMock()
        tx.run.return_value.data.side_effect = [
            [],  # ambiguous
            [],  # hydrate facts req 1
            [{"entity_id": c.identity, "name": c.identity, "kind": "Policy"} for c in cands_req1],  # validate req 1
            [],  # hydrate facts req 2
            [{"entity_id": c.identity, "name": c.identity, "kind": "Policy"} for c in cands_req2],  # validate req 2
            [],  # BFS
        ]"""

replacement = """        tx = MagicMock()
        def mock_query(cypher, **kwargs):
            res = MagicMock()
            if cypher == VALIDATE_ENTITIES:
                eids = kwargs.get("entity_ids", [])
                res.data.return_value = [{"entity_id": eid, "name": eid, "kind": "Policy"} for eid in eids]
            else:
                res.data.return_value = []
            return res

        tx.run.side_effect = mock_query"""

norm_content = content.replace("\r\n", "\n")
norm_target = target.replace("\r\n", "\n")
norm_replacement = replacement.replace("\r\n", "\n")

assert norm_target in norm_content, "Target not found!"
norm_content = norm_content.replace(norm_target, norm_replacement, 1)
p.write_text(norm_content, encoding="utf-8")
print("Updated test_02 in test_stage3_bfs_budget_fairness.py")
