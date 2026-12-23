"""Plain RAG contracts: source provenance, publication, isolation and scoring."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
from fastapi.testclient import TestClient

from app.main import app
from app.rag.rag_service import RAGService, NO_INFORMATION
from app.rag.vector_index import VectorIndex, VectorIndexUnavailable
from app.rag.vector_retrieval import pack_context
from scripts.compare_rag_graphrag import evidence_metrics, summarize


class Encoder:
    model_name = 'deterministic-test'
    revision = 'v1'
    dimension = 2
    max_tokens = 512

    def encode_passages(self, texts):
        return np.array([[1, 0] if 'holiday' in t.lower() else [0, 1] for t in texts], dtype=np.float32)

    def encode_queries(self, texts):
        return self.encode_passages(texts)


class IndexTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.docs = self.root / 'documents'
        self.docs.mkdir()
        self.index_dir = self.root / 'index'
        self.backend = Encoder()
        self.metadata = {}
        self.add_document('holiday.md', '# Holiday\n\n38 days, including bank holidays.')
        self.add_document('security.md', '# Security\n\nUse a password manager.')

    def add_document(self, source, text, **metadata):
        (self.docs / source).write_text(text, encoding='utf-8')
        self.metadata[source] = dict(status='approved', approved_by='test reviewer', **metadata)
        (self.docs / 'metadata.json').write_text(json.dumps(self.metadata), encoding='utf-8')

    def build(self):
        return VectorIndex.build(self.backend, self.docs, self.index_dir)

    def load(self):
        return VectorIndex.load(self.backend, self.docs, self.index_dir)

    def test_round_trip_search_has_source_text_and_no_graph_access(self):
        with patch('app.rag.neo4j_store.Neo4jStore.query', side_effect=AssertionError('Graph access')):
            self.build()
            index = self.load()
            hits = index.search('holiday', self.backend, 1, .8)
        self.assertEqual(hits[0]['source'], 'holiday.md')
        self.assertIn('38 days', hits[0]['content'])
        self.assertEqual(hits[0]['score'], 1.)

    def test_rejects_missing_stale_and_revoked_index(self):
        with self.assertRaises(VectorIndexUnavailable):
            self.load()
        self.build()
        (self.docs / 'holiday.md').write_text('Changed policy', encoding='utf-8')
        with self.assertRaisesRegex(VectorIndexUnavailable, 'changed'):
            self.load()
        self.build()
        self.metadata['holiday.md']['status'] = 'retired'
        (self.docs / 'metadata.json').write_text(json.dumps(self.metadata), encoding='utf-8')
        with self.assertRaises(VectorIndexUnavailable):
            self.load()

    def test_model_mismatch_and_corrupt_vectors_fail_closed(self):
        self.build()
        self.backend.revision = 'v2'
        with self.assertRaises(VectorIndexUnavailable):
            self.load()
        self.backend.revision = 'v1'
        folder = self.index_dir / (self.index_dir / 'current').read_text()
        (folder / 'vectors.npy').write_bytes(b'broken')
        with self.assertRaisesRegex(VectorIndexUnavailable, 'checksum'):
            self.load()

    def test_draft_future_and_changed_approved_content_are_excluded(self):
        self.add_document('draft.md', 'Draft secret', status_override='unused')
        self.metadata['draft.md']['status'] = 'draft'
        self.add_document('future.md', 'Future policy', effective_from='2999-01-01')
        self.add_document('changed.md', 'Changed approved policy', approval_sha256='wrong-hash')
        index = self.build()
        self.assertEqual({c['source'] for c in index.chunks}, {'holiday.md', 'security.md'})

    def test_failed_build_preserves_previous_pointer(self):
        original = self.build().manifest['build_id']
        self.backend.revision = 'v2'
        with patch.object(self.backend, 'encode_passages', side_effect=RuntimeError('encoder failed')):
            with self.assertRaises(RuntimeError):
                self.build()
        self.backend.revision = 'v1'
        self.assertEqual(self.load().manifest['build_id'], original)

    def test_passages_are_split_to_fit_encoder_without_losing_tail(self):
        self.backend.passage_token_count = lambda text: len(text) + 2
        self.backend.max_tokens = 128
        self.add_document('long.md', '# Long\n\n' + 'holiday content ' * 180 + 'UNIQUE_TAIL')
        index = self.build()
        self.assertTrue(all(len(c['content']) + 2 <= 128 for c in index.chunks))
        self.assertTrue(any('UNIQUE_TAIL' in c['content'] for c in index.chunks))

    def test_empty_approved_corpus_is_not_published(self):
        for meta in self.metadata.values():
            meta['status'] = 'draft'
        (self.docs / 'metadata.json').write_text(json.dumps(self.metadata), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'No approved'):
            self.build()
        self.assertFalse((self.index_dir / 'current').exists())

    def test_threshold_can_return_empty_context(self):
        self.add_document('security.md', '# Holiday\n\nOther holiday information')
        index = self.build()
        self.assertEqual(index.search('security', self.backend, 3, .8), [])


class ContextAndScoringTests(unittest.TestCase):
    def test_budget_skips_oversized_passage_without_dangling_citations(self):
        hits = [dict(title='Too long', source='large.md', content='a' * 2000),
                dict(title='Short', source='small.md', content='38 days')]
        context, sources = pack_context(hits, 500)
        self.assertLessEqual(len(context), 500)
        self.assertIn('[1] Short', context)
        self.assertNotIn('[2]', context)
        self.assertEqual(sources[0]['citation_id'], 1)
        case = dict(kind='supported', document='large.md', source_quote='aaa')
        self.assertFalse(evidence_metrics(case, sources)['exact_evidence_hit'])

    def test_evidence_hit_requires_both_correct_source_and_quote(self):
        case = dict(kind='supported', document='holiday.md', source_quote='38 days')
        self.assertFalse(evidence_metrics(case, [dict(source='other.md', content='38 days')])['exact_evidence_hit'])
        self.assertFalse(evidence_metrics(case, [dict(source='holiday.md', content='Other policy')])['exact_evidence_hit'])
        self.assertTrue(evidence_metrics(case, [dict(source='holiday.md', content='38  days')])['exact_evidence_hit'])

    def test_multi_source_hit_requires_all_gold_evidence(self):
        case = dict(kind='supported', gold_evidence=[dict(document='a.md', source_quote='First'),
                                                    dict(document='b.md', source_quote='Second')])
        result = evidence_metrics(case, [dict(source='a.md', content='First')])
        self.assertFalse(result['exact_evidence_hit'])
        self.assertEqual(result['evidence_coverage'], .5)
        result = evidence_metrics(case, [dict(source='a.md', content='First'), dict(source='b.md', content='Second')])
        self.assertTrue(result['exact_evidence_hit'])

    def test_summary_separates_errors_and_unsupported_retrieval(self):
        base = dict(mode='rag', language='vi', topic='holiday', kind='supported')
        rows = [dict(base, retrieval_ms=10, metrics=dict(source_hit=True, reciprocal_rank=1, exact_evidence_hit=True)),
                dict(base, error={'type': 'unavailable'}),
                dict(base, kind='unsupported', retrieval_ms=20, metrics=dict(has_context_for_unsupported=True))]
        result = summarize(rows)['rag']['all']
        self.assertEqual(result['errors'], 1)
        self.assertEqual(result['supported_scored'], 1)
        self.assertEqual(result['unsupported_context_rate'], 1.)


class AnswerAndAPITests(unittest.TestCase):
    def test_empty_context_makes_no_model_call(self):
        service = object.__new__(RAGService)
        with patch('app.rag.rag_service.complete', side_effect=AssertionError('Unnecessary LLM call')):
            result = service.generate('question', '', [])
        self.assertEqual(result['answer'], NO_INFORMATION)
        self.assertFalse(result['model_called'])

    def test_invalid_citation_is_rejected_and_provider_usage_is_recorded(self):
        service = object.__new__(RAGService)
        service.client = SimpleNamespace(base_url='http://localhost/v1')
        service.fallback_client = None
        response = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='Policy [9]'))], usage=None)
        with patch('app.rag.rag_service.complete', return_value=(response, {'model': 'test-model'})):
            result = service.generate('question', '[1] source', [dict(source='a.md')])
        self.assertEqual(result['answer'], NO_INFORMATION)
        self.assertIn('invalid_citation', result['citation_checks'])
        self.assertEqual(result['model'], 'test-model')

    def test_rag_api_never_initializes_graph(self):
        service = Mock()
        service.answer.return_value = {'answer': 'RAG response', 'sources': [], 'retrieval': {'strategy': 'rag'}}
        with patch('app.main.kb', side_effect=AssertionError('Graph initialized')), patch('app.main.rag_service', return_value=service):
            response = TestClient(app).post('/api/chat', json={'message': 'Holiday?', 'mode': 'rag'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['retrieval']['strategy'], 'rag')

    def test_rag_missing_index_is_structured_503_and_invalid_mode_is_422(self):
        service = Mock()
        service.answer.side_effect = VectorIndexUnavailable('Build the chunk index')
        with patch('app.main.rag_service', return_value=service):
            client = TestClient(app)
            response = client.post('/api/chat', json={'message': 'Holiday?', 'mode': 'rag'})
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.json()['code'], 'rag_index_unavailable')
            self.assertEqual(client.post('/api/chat', json={'message': 'Holiday?', 'mode': 'unknown'}).status_code, 422)

    def test_reindex_submits_rag_job_without_graph_initialization(self):
        with patch('app.rag.jobs.submit', return_value={'id': 'test', 'kind': 'rag_index', 'status': 'queued'}) as submit, \
                patch('app.main.kb', side_effect=AssertionError('Graph initialized')):
            response = TestClient(app).post('/api/rag/reindex')
        self.assertEqual(response.status_code, 202)
        self.assertEqual(submit.call_args.args[0], 'rag_index')


if __name__ == '__main__':
    unittest.main()
