from pathlib import Path

path = Path("tests/test_embedding_bfs_retrieval.py")
content = path.read_text(encoding="utf-8")

target = """    # 1. Semantic Entity zero lexical overlap brings adjacent Facts into consideration
    def test_01_entity_semantic_zero_lexical_overlap(self):
        scope = "hr-test"
        backend = FakeEmbeddingBackend(dimension=32)
        self._create_mock_build(scope=scope, generation="gen-1", build_id="b1", model_name=backend.model_name, model_revision=backend.revision)
        index = IndexRegistry.load_current(scope, backend=backend)

        # Cross-lingual Vietnamese query has zero lexical overlap with English node names
        cands, trace = get_semantic_candidates("Nghỉ phép năm bao nhiêu ngày?", index, backend, limit=4, score_threshold=-1.0)
        entity_cands = [c for c in cands if c.kind == "entity"]
        self.assertTrue(len(entity_cands) > 0)

        # Verify that hydration of this entity candidate retrieves adjacent facts
        tx = MagicMock()
        tx.run.return_value.data.return_value = [{
            "row": {"id": 201, "source_node": "Holiday Policy", "relation": "HAS_DURATION", "target_node": "38 Days",
                    "evidence": "Team members have 38 days of annual leave.", "status": "approved", "source_doc": "benefits/taking_holiday.md"},
            "source_metadata": "{}", "target_metadata": "{}", "chunk_context": "Chunk text", "seed_entity_id": entity_cands[0].identity,
        }]

        facts, h_trace = hydrate_semantic_candidates(entity_cands, tx, scope=scope, ambiguous_sources=[])
        self.assertEqual(len(facts), 1)
        self.assertEqual(facts[0].retrieval_path, "neo4j_semantic_entity")
        self.assertEqual(facts[0].business_depth, 1)"""

replacement = """    # 1. Semantic Entity zero lexical overlap validates seed and expands ONLY via BFS (not in hydration)
    def test_01_entity_semantic_zero_lexical_overlap(self):
        scope = "hr-test"
        backend = FakeEmbeddingBackend(dimension=32)
        self._create_mock_build(scope=scope, generation="gen-1", build_id="b1", model_name=backend.model_name, model_revision=backend.revision)
        index = IndexRegistry.load_current(scope, backend=backend)

        # Cross-lingual Vietnamese query has zero lexical overlap with English node names
        cands, trace = get_semantic_candidates("Nghỉ phép năm bao nhiêu ngày?", index, backend, limit=4, score_threshold=-1.0)
        entity_cands = [c for c in cands if c.kind == "entity"]
        self.assertTrue(len(entity_cands) > 0)

        # Verify that hydration of entity candidates validates seeds without expanding adjacent facts
        tx = MagicMock()
        tx.run.return_value.data.return_value = [
            {"entity_id": entity_cands[0].identity, "name": "Holiday Policy", "kind": "Policy"}
        ]

        facts, h_trace = hydrate_semantic_candidates(entity_cands, tx, scope=scope, ambiguous_sources=[])
        # Hydration must NOT retrieve adjacent facts from entities
        self.assertEqual(len(facts), 0)
        self.assertEqual(h_trace["hydrated_entities_facts"], 0)
        self.assertIn(entity_cands[0].identity, h_trace["valid_entity_seeds"])

        # End-to-end verification: BFS expands the validated entity seed at depth 1
        coord = GraphRetrievalCoordinator(
            scope=scope,
            backend=backend,
            config=RetrievalConfig(max_business_depth=1, strategy="embedding_bfs", semantic_score_threshold=-1.0),
        )
        fact_row = {
            "row": {"id": 201, "source_node": "Holiday Policy", "relation": "HAS_DURATION", "target_node": "38 Days",
                    "evidence": "Team members have 38 days of annual leave.", "status": "approved", "source_doc": "benefits/taking_holiday.md"},
            "s_id": entity_cands[0].identity, "s_name": "Holiday Policy", "s_kind": "Policy", "s_metadata": "{}",
            "t_id": "ent_38days", "t_name": "38 Days", "t_kind": "Concept", "t_metadata": "{}",
            "chunk_context": "Chunk text", "direction": "forward", "seed_entity_id": entity_cands[0].identity,
        }
        with patch.object(Neo4jStore, "state", return_value={"ready": True, "generation": "gen-1", "revision": 1}):
            def mock_read(callback, timeout=None):
                tx_bfs = MagicMock()
                tx_bfs.run.return_value.data.side_effect = [
                    [],  # ambiguous
                    [],  # hydrate facts (none)
                    [{"entity_id": entity_cands[0].identity, "name": "Holiday Policy", "kind": "Policy"}],  # validate entities
                    [fact_row],  # batch adjacency BFS depth 1
                ]
                return callback(tx_bfs)
            with patch.object(Neo4jStore, "read", side_effect=mock_read):
                res = coord.retrieve("Nghỉ phép năm bao nhiêu ngày?")
        self.assertEqual(len(res.facts), 1)
        self.assertEqual(res.facts[0].retrieval_path, "neo4j_bfs")
        self.assertEqual(res.facts[0].business_depth, 1)

        # When BFS is disabled (embedding_only), entity candidates are not expanded outside BFS -> 0 facts
        coord_off = GraphRetrievalCoordinator(
            scope=scope,
            backend=backend,
            config=RetrievalConfig(max_business_depth=1, strategy="embedding_only", semantic_score_threshold=-1.0),
        )
        with patch.object(Neo4jStore, "state", return_value={"ready": True, "generation": "gen-1", "revision": 1}):
            def mock_read_off(callback, timeout=None):
                tx_off = MagicMock()
                tx_off.run.return_value.data.side_effect = [
                    [],  # ambiguous
                    [],  # hydrate facts (none)
                    [{"entity_id": entity_cands[0].identity, "name": "Holiday Policy", "kind": "Policy"}],  # validate entities
                ]
                return callback(tx_off)
            with patch.object(Neo4jStore, "read", side_effect=mock_read_off):
                res_off = coord_off.retrieve("Nghỉ phép năm bao nhiêu ngày?")
        self.assertEqual(len(res_off.facts), 0)"""

norm_content = content.replace("\r\n", "\n")
norm_target = target.replace("\r\n", "\n")
norm_replacement = replacement.replace("\r\n", "\n")

if norm_target not in norm_content:
    print("ERROR: target not found in test_embedding_bfs_retrieval.py!")
else:
    new_content = norm_content.replace(norm_target, norm_replacement, 1)
    path.write_text(new_content, encoding="utf-8")
    print("SUCCESS: Updated test_01_entity_semantic_zero_lexical_overlap!")
