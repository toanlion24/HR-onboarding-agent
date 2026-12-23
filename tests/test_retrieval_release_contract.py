"""Release contracts: windows, exported paths, common routing and deadlines."""
from dataclasses import asdict
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
import unittest
import numpy as np

from app.config import settings
from app.rag.citation_registry import stable_fact_key
from app.rag.graph_retrieval import (GraphRetrievalCoordinator, RetrievalConfig,
    RetrievalDeadlineExceeded, BATCH_ENTITY_ADJACENCY)
from app.rag.semantic_linking import HYDRATE_ENTITIES, VALIDATE_ENTITIES, SemanticCandidate
from app.rag.neo4j_store import Neo4jStore
from app.rag.retrieval_plan import Requirement
from app.rag.service import HRKnowledgeBase


class Encoder:
    def __init__(self, now=None):
        self.query_calls = 0
        self.passage_calls = 0
        self.now = now

    def encode_queries(self, texts):
        self.query_calls += 1
        return np.array([[0., 1.] if t == 'other requirement' else [1., 0.] for t in texts])

    def encode_passages(self, texts):
        self.passage_calls += 1
        if self.now is not None:
            self.now[0] += 2.0
        return np.array([[1., 0.] for t in texts])


def wrapper(identity, source, target):
    return {'row': {'id': identity, 'fact_id': str(identity), 'source_node': source,
        'target_node': target, 'relation': 'REQUIRES', 'evidence': f'{source} requires {target}.',
        'source_doc': 'policy.md', 'chunk_id': str(identity), 'version': '1',
        'source_entity_id': source, 'target_entity_id': target},
        's_id': source, 't_id': target, 's_name': source, 't_name': target,
        's_kind': 'Policy', 't_kind': 'Procedure', 'seed_entity_id': source}


def retrieve(rows=None, vectors=None, now=None, requirements=None):
    backend = Encoder(now)
    config = RetrievalConfig(max_seed_entities=1, max_elapsed_ms=1000)
    coord = GraphRetrievalCoordinator(backend=backend, config=config)
    index = SimpleNamespace(fact_vectors=np.asarray(vectors) if vectors is not None else None,
        fact_records=[SimpleNamespace(identity=identity, row_index=i) for i, identity in enumerate(rows or [])])
    candidate = SemanticCandidate('entity', 'A', .99, coord.scope, 'g', 'h', {})
    a, b = wrapper(1, 'A', 'B'), wrapper(2, 'B', 'C')
    tx = MagicMock()
    def query(cypher, **kw):
        data = []
        if cypher == VALIDATE_ENTITIES:
            data = [{'entity_id': 'A', 'name': 'A', 'kind': 'Policy'}]
        if cypher == HYDRATE_ENTITIES:
            data = [a]
        if cypher == BATCH_ENTITY_ADJACENCY:
            data = [a] if 'A' in kw['entity_ids'] else [b]
        out = MagicMock()
        out.data.return_value = data
        return out
    tx.run.side_effect = query
    with patch.object(Neo4jStore, 'state', return_value={'ready': True, 'generation': 'g', 'revision': 1}), \
         patch.object(Neo4jStore, 'read', side_effect=lambda fn, **kw: fn(tx)), \
         patch('app.rag.graph_retrieval.IndexRegistry.load_current', return_value=index), \
         patch('app.rag.graph_retrieval.get_semantic_candidates', return_value=([candidate], {})), \
         patch('app.rag.graph_retrieval.get_ambiguous_document_sources', return_value=[]):
        result = coord.retrieve(requirements or 'question')
    return result, backend


class RetrievalReleaseTests(unittest.TestCase):
    def test_conversation_clock_uses_runtime_time_not_model_knowledge(self):
        from datetime import datetime, timezone
        from app.rag.conversation import conversation_prompt
        with patch('app.rag.conversation.datetime') as clock:
            clock.now.return_value = datetime(2026, 11, 3, 17, 15, tzinfo=timezone.utc)
            prompt = conversation_prompt()
        self.assertIn('2026-11-04T00:15:00+07:00', prompt)

    def test_window_row_order_cannot_change_admitted_facts(self):
        a, _ = retrieve(['1', '2', '2'], [[1, 0], [1, 0], [0, 1]])
        b, _ = retrieve(['1', '2', '2'], [[1, 0], [0, 1], [1, 0]])
        self.assertEqual({f.fact_id for f in a.selected_facts}, {'1', '2'})
        self.assertEqual([f.fact_id for f in a.selected_facts], [f.fact_id for f in b.selected_facts])

    def test_exported_fact_contains_real_parent_and_requirement_binding(self):
        result, _ = retrieve(['1', '2'], [[1, 0], [1, 0]],
            requirements=[Requirement('r1', 'question'), Requirement('r2', 'other requirement')])
        first = next(f for f in result.selected_facts if f.fact_id == '1')
        second = next(f for f in result.selected_facts if f.fact_id == '2')
        row = asdict(second)
        self.assertEqual(row['parent_fact_keys'], [stable_fact_key(first)])
        self.assertEqual(row['requirement_ids'], ['r1'])
        self.assertEqual(row['business_depth'], 2)
        self.assertTrue(any(p['selected_for_context'] and p['business_depth'] == 2
                            for p in result.trace['evidence_paths']))

    def test_cached_vectors_avoid_encoder_and_queries_encode_once(self):
        _, backend = retrieve(['1', '2'], [[1, 0], [1, 0]])
        self.assertEqual(backend.passage_calls, 0)
        self.assertEqual(backend.query_calls, 1)

    def test_slow_encoder_cannot_publish_evidence_after_deadline(self):
        now = [100.0]
        with patch('app.rag.graph_retrieval.time.monotonic', side_effect=lambda: now[0]), \
             self.assertRaises(RetrievalDeadlineExceeded):
            retrieve(now=now)

    def test_entity_seed_score_does_not_admit_irrelevant_adjacent_fact(self):
        result, _ = retrieve(['1', '2'], [[0, 1], [1, 0]])
        self.assertNotIn('1', [f.fact_id for f in result.selected_facts])
        self.assertIn('2', [f.fact_id for f in result.selected_facts])

    def test_all_flag_combinations_reach_same_single_coordinator(self):
        for multihop in (False, True):
            for bfs in (False, True):
                kb = HRKnowledgeBase.__new__(HRKnowledgeBase)
                kb._plan_retrieval = MagicMock(return_value=(None, {}))
                kb._resolve_turn = MagicMock(return_value=(None, {}))
                kb._answer_multihop = MagicMock(side_effect=AssertionError('old route'))
                with patch.object(settings, 'multihop_enabled', multihop), \
                     patch.object(settings, 'graph_bfs_enabled', bfs), \
                     patch('app.rag.service.GraphRetrievalCoordinator') as coord:
                    coord.return_value.config.max_elapsed_ms = 1500
                    coord.return_value.retrieve.return_value = SimpleNamespace(
                        selected_facts=[], context='', sources=[], citation_map={}, trace={})
                    result = kb.answer('An unfamiliar standalone question')
                self.assertEqual(coord.call_count, 1)
                self.assertEqual(coord.return_value.retrieve.call_count, 1)
                kb._answer_multihop.assert_not_called()
                self.assertEqual(result['sources'], [])

    def test_zero_budget_does_not_touch_graph_or_encoder(self):
        backend = MagicMock()
        with patch.object(Neo4jStore, 'state') as state, self.assertRaises(RetrievalDeadlineExceeded):
            GraphRetrievalCoordinator(backend=backend).retrieve('question', timeout=0)
        state.assert_not_called()
        backend.encode_queries.assert_not_called()
