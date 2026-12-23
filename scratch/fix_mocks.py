from pathlib import Path

path = Path("tests/test_embedding_bfs_retrieval.py")
content = path.read_text(encoding="utf-8")

old_01 = """        with patch.object(Neo4jStore, "state", return_value={"ready": True, "generation": "gen-1", "revision": 1}):
            def mock_read(callback, timeout=None):
                tx_bfs = MagicMock()
                tx_bfs.run.return_value.data.side_effect = [
                    [],  # ambiguous
                    [],  # hydrate facts (none)
                    [{"entity_id": entity_cands[0].identity, "name": "Holiday Policy", "kind": "Policy"}],  # validate entities
                    [fact_row],  # batch adjacency BFS depth 1
                ]
                return callback(tx_bfs)
            with patch.object(Neo4jStore, "read", side_effect=mock_read):"""

new_01 = """        with patch.object(Neo4jStore, "state", return_value={"ready": True, "generation": "gen-1", "revision": 1}):
            tx_bfs = MagicMock()
            tx_bfs.run.return_value.data.side_effect = [
                [],  # ambiguous
                [],  # hydrate facts (none)
                [{"entity_id": entity_cands[0].identity, "name": "Holiday Policy", "kind": "Policy"}],  # validate entities
                [fact_row],  # batch adjacency BFS depth 1
            ]
            def mock_read(callback, timeout=None):
                return callback(tx_bfs)
            with patch.object(Neo4jStore, "read", side_effect=mock_read):"""

old_08 = """        with patch.object(Neo4jStore, "state", return_value={"ready": True, "generation": "gen-1", "revision": 1}):
            def mock_read(callback, timeout=None):
                tx = MagicMock()
                tx.run.return_value.data.side_effect = [
                    [],  # ambiguous sources
                    [{"row": {"id": 101, "source_node": "Emp", "relation": "APPLIES", "target_node": "Scheme",
                              "evidence": "Emp applies for Scheme", "status": "approved", "source_doc": "s.md"},
                      "source_metadata": "{}", "target_metadata": "{}", "chunk_context": "ctx",
                      "source_entity_id": "emp_ent", "target_entity_id": "scheme_ent"}],  # hydrate facts
                    [],  # hydrate entities
                    # Depth 1 adjacency (Scheme -> Manager)
                    [{"row": {"id": 102, "source_node": "Scheme", "relation": "MANAGED_BY", "target_node": "Line Manager",
                              "evidence": "Scheme managed by Line Manager", "status": "approved", "source_doc": "s.md"},
                      "s_id": "scheme_ent", "s_name": "Scheme", "s_kind": "Policy", "s_metadata": "{}",
                      "t_id": "mgr_ent", "t_name": "Line Manager", "t_kind": "Role", "t_metadata": "{}",
                      "chunk_context": "ctx", "direction": "forward", "seed_entity_id": "scheme_ent"}],
                    # Depth 2 adjacency (Line Manager -> Approval Authority)
                    [{"row": {"id": 103, "source_node": "Line Manager", "relation": "HAS_AUTHORITY", "target_node": "Approval Authority",
                              "evidence": "Line Manager has approval authority", "status": "approved", "source_doc": "s.md"},
                      "s_id": "mgr_ent", "s_name": "Line Manager", "s_kind": "Role", "s_metadata": "{}",
                      "t_id": "auth_ent", "t_name": "Approval Authority", "t_kind": "Role", "t_metadata": "{}",
                      "chunk_context": "ctx", "direction": "forward", "seed_entity_id": "mgr_ent"}],
                ]
                return callback(tx)

            with patch.object(Neo4jStore, "read", side_effect=mock_read):"""

new_08 = """        with patch.object(Neo4jStore, "state", return_value={"ready": True, "generation": "gen-1", "revision": 1}):
            tx = MagicMock()
            tx.run.return_value.data.side_effect = [
                [],  # ambiguous sources
                [{"row": {"id": 101, "source_node": "Emp", "relation": "APPLIES", "target_node": "Scheme",
                          "evidence": "Emp applies for Scheme", "status": "approved", "source_doc": "s.md"},
                  "source_metadata": "{}", "target_metadata": "{}", "chunk_context": "ctx",
                  "source_entity_id": "emp_ent", "target_entity_id": "scheme_ent"}],  # hydrate facts
                [],  # hydrate entities
                # Depth 1 adjacency (Scheme -> Manager)
                [{"row": {"id": 102, "source_node": "Scheme", "relation": "MANAGED_BY", "target_node": "Line Manager",
                          "evidence": "Scheme managed by Line Manager", "status": "approved", "source_doc": "s.md"},
                  "s_id": "scheme_ent", "s_name": "Scheme", "s_kind": "Policy", "s_metadata": "{}",
                  "t_id": "mgr_ent", "t_name": "Line Manager", "t_kind": "Role", "t_metadata": "{}",
                  "chunk_context": "ctx", "direction": "forward", "seed_entity_id": "scheme_ent"}],
                # Depth 2 adjacency (Line Manager -> Approval Authority)
                [{"row": {"id": 103, "source_node": "Line Manager", "relation": "HAS_AUTHORITY", "target_node": "Approval Authority",
                          "evidence": "Line Manager has approval authority", "status": "approved", "source_doc": "s.md"},
                  "s_id": "mgr_ent", "s_name": "Line Manager", "s_kind": "Role", "s_metadata": "{}",
                  "t_id": "auth_ent", "t_name": "Approval Authority", "t_kind": "Role", "t_metadata": "{}",
                  "chunk_context": "ctx", "direction": "forward", "seed_entity_id": "mgr_ent"}],
            ]
            def mock_read(callback, timeout=None):
                return callback(tx)

            with patch.object(Neo4jStore, "read", side_effect=mock_read):"""

content_norm = content.replace("\r\n", "\n")
old_01_norm = old_01.replace("\r\n", "\n")
new_01_norm = new_01.replace("\r\n", "\n")
old_08_norm = old_08.replace("\r\n", "\n")
new_08_norm = new_08.replace("\r\n", "\n")

assert old_01_norm in content_norm, "old_01 not found"
content_norm = content_norm.replace(old_01_norm, new_01_norm)
assert old_08_norm in content_norm, "old_08 not found"
content_norm = content_norm.replace(old_08_norm, new_08_norm)

path.write_text(content_norm, encoding="utf-8")
print("Updated test_01 and test_08 successfully!")
