"""Retrieval failures are availability errors, never accidental HTTP 500."""
import unittest
from unittest.mock import Mock, patch
from fastapi.testclient import TestClient
from app.main import app
from app.rag.graph_retrieval import RetrievalDeadlineExceeded, RetrievalUnavailable, GraphConsistencyError
from app.config import settings


class RetrievalHTTPErrorTests(unittest.TestCase):
    def test_startup_warms_with_initialization_budget_not_user_deadline(self):
        with patch('app.main.kb') as kb, \
             patch('app.main.Neo4jStore.state', return_value={'ready': True, 'generation': 'g'}), \
             patch('app.main.Neo4jStore.close'), \
             patch('app.rag.ingestion.recover_uploads'), \
             patch('app.rag.jobs.interrupt_old_jobs'), \
             patch('app.rag.jobs.shutdown_jobs'), \
             patch('app.rag.embeddings.get_embedding_backend') as backend, \
             patch('app.rag.semantic_index.IndexRegistry.load_current'), \
             patch('app.main.GraphRetrievalCoordinator') as warm:
            with TestClient(app) as client:
                self.assertEqual(client.get('/').status_code, 200)
            backend.return_value.encode_queries.assert_called_once()
            self.assertGreater(warm.call_args.kwargs['config'].max_elapsed_ms, settings.bfs_max_elapsed_ms)
            warm.return_value.retrieve.assert_called_once()

    def test_search_dependency_deadline_and_consistency_failures_return_503(self):
        client = TestClient(app, raise_server_exceptions=False)
        for error in (RetrievalDeadlineExceeded('deadline'), RetrievalUnavailable('index unavailable'),
                      GraphConsistencyError('generation changed')):
            kb = Mock()
            kb.search_graph.side_effect = error
            with patch('app.main.kb', return_value=kb):
                response = client.get('/api/graph/search', params={'q': 'pension'})
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.json()['code'], 'graph_unavailable')
            self.assertEqual(response.headers['retry-after'], '3')

    def test_chat_dependency_failures_return_503(self):
        from app.rag.neo4j_store import GraphUnavailable
        client = TestClient(app, raise_server_exceptions=False)
        for error in (RetrievalDeadlineExceeded('deadline exceeded'),
                      RetrievalUnavailable('index stale or missing'),
                      GraphConsistencyError('generation changed mid-traversal'),
                      GraphUnavailable('database connection lost')):
            kb = Mock()
            kb.answer.side_effect = error
            with patch('app.main.kb', return_value=kb):
                response = client.post('/api/chat', json={'message': 'What is the leave policy?'})
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.json()['code'], 'graph_unavailable')
            self.assertEqual(response.headers['retry-after'], '3')

    def test_chat_successful_search_with_no_evidence_returns_200(self):
        client = TestClient(app, raise_server_exceptions=False)
        kb = Mock()
        kb.answer.return_value = {
            "answer": "Mình chưa tìm được bằng chứng phù hợp với câu hỏi này trong hệ thống.",
            "sources": [],
            "retrieval": {"strategy": "graph", "best_score": 0.0, "used_context": False, "graph_facts": []}
        }
        with patch('app.main.kb', return_value=kb):
            response = client.post('/api/chat', json={'message': 'Alien policy on Mars?'})
        self.assertEqual(response.status_code, 200)
        self.assertIn("chưa tìm được bằng chứng", response.json()['answer'])
        self.assertEqual(response.json()['sources'], [])
