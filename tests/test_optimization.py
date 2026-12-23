import hashlib
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch
from uuid import uuid4

from fastapi.testclient import TestClient
from app.config import settings
from app.main import app
from app.rag.answer_checks import answer_issues
from app.rag.ingestion import stage_upload,approve_upload,recover_uploads
from app.rag.jobs import shutdown_jobs,get_job
from app.rag.loaders import DocumentLoader
from app.rag.models import GraphFact
from app.rag.neo4j_store import Neo4jStore,prepare_payload
from app.rag.retrievers import GraphExtractionError,GraphRetriever
from app.rag.service import HRKnowledgeBase
from test_graph import llm,triple


class AnswerValidationTests(unittest.TestCase):
    def fact(self):return GraphFact('Holiday','HAS_DURATION','12 days','policy.md','Holiday',
        evidence='Employees get 12 days and the maximum is £2500.',country='GB',organization='Made Tech')

    def test_wrong_citation_number_unit_and_currency_are_blocked(self):
        f=self.fact()
        for answer,issue in [('999 ngày [99]','invalid_citation'),('999 ngày [1]','unsupported_number'),
                             ('12 tháng [1]','unsupported_unit'),('2500 VND [1]','unsupported_currency'),
                             ('12 ngày','missing_citation')]:
            with self.subTest(answer=answer):self.assertIn(issue,answer_issues(answer,[f]))

    def test_supported_group_citations_and_numbered_list_survive(self):
        self.assertEqual(answer_issues('1. 12 ngày [1, 2]',[self.fact(),self.fact()]),[])
        self.assertEqual(answer_issues('Tối đa 2.500 GBP [1]',[self.fact()]),[])
        f=self.fact();f.evidence='One day requires one week notice.'
        self.assertEqual(answer_issues('1 ngày, báo trước 1 tuần [1]',[f]),[])

    def test_bad_model_output_falls_back_to_real_evidence(self):
        kb=HRKnowledgeBase.__new__(HRKnowledgeBase);kb.client=Mock();kb.fallback_client=None
        kb.search_graph=Mock(return_value=[self.fact()])
        response=SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='999 ngày [99]'))])
        with patch('app.rag.service.complete',return_value=(response,{})):
            result=kb.answer('How many annual leave days can I take?')
        self.assertNotIn('999',result['answer']);self.assertEqual(result['retrieval']['answer_mode'],'verified_source_excerpt')

    def test_vietnam_jurisdiction_request_does_not_apply_uk_policy(self):
        kb=HRKnowledgeBase.__new__(HRKnowledgeBase);kb.search_graph=Mock(return_value=[self.fact()])
        with patch('app.rag.service.complete') as complete:
            result=kb.answer('Theo luật Việt Nam phép năm bao nhiêu ngày?')
        complete.assert_not_called();self.assertEqual(result['retrieval']['intent'],'scope_mismatch')

    def test_new_metadata_is_draft_and_approved_requires_named_reviewer(self):
        self.assertEqual(DocumentLoader.metadata_for('new.md',{})['status'],'draft')
        with self.assertRaises(ValueError):DocumentLoader.metadata_for('new.md',{'new.md':{'status':'approved'}})


@unittest.skipUnless(os.getenv('RUN_NEO4J_TESTS')=='1','Requires Neo4j')
class UploadIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.docs=self.root/'documents';self.docs.mkdir()
        self.scope='hr-test-'+uuid4().hex
        self.patcher=patch.multiple(settings,data_dir=self.root,documents_dir=self.docs,neo4j_scope=self.scope);self.patcher.start()
        Neo4jStore.ensure_schema();self.kb=HRKnowledgeBase.__new__(HRKnowledgeBase);self.kb.client=llm([triple()])
        (self.docs/'policy.md').write_text('Holiday applies to employees.',encoding='utf-8')
        (self.docs/'metadata.json').write_text(json.dumps({'policy.md':{'status':'approved','approved_by':'Test reviewer'}}),encoding='utf-8')
        self.kb.ingest()

    def tearDown(self):
        shutdown_jobs()
        Neo4jStore.write(lambda tx:tx.run('MATCH (n:HRGraphV2 {scope:$scope}) DETACH DELETE n',scope=self.scope).consume())
        self.patcher.stop();self.temp.cleanup()

    def stage(self):return stage_upload('policy.md',b'New holiday applies to employees.')

    def wait(self,identity):
        deadline=time.monotonic()+10
        while time.monotonic()<deadline:
            state=get_job(identity)
            if state['status'] not in {'queued','running'}:return state
            time.sleep(.01)
        self.fail('Job did not finish')

    def test_staging_and_failed_extraction_preserve_active_source_and_graph(self):
        before=Neo4jStore.fingerprint();original=(self.docs/'policy.md').read_bytes()
        package=self.stage();self.kb.client=llm([])
        self.kb.client.chat.completions.create.side_effect=RuntimeError('simulated provider failure')
        with self.assertRaises(GraphExtractionError):approve_upload(self.kb,package['package'],'Test reviewer')
        self.assertEqual((self.docs/'policy.md').read_bytes(),original)
        self.assertEqual(Neo4jStore.fingerprint(),before)

    def test_failed_publication_rolls_files_and_manifest_back(self):
        before=Neo4jStore.fingerprint();original=(self.docs/'policy.md').read_bytes();metadata=(self.docs/'metadata.json').read_bytes()
        package=self.stage();self.kb.client=llm([triple('New holiday','Employee','New holiday applies to employees.')])
        with patch.object(Neo4jStore,'_advance',side_effect=ValueError('forced transaction rollback')):
            with self.assertRaises(ValueError):approve_upload(self.kb,package['package'],'Test reviewer')
        self.assertEqual((self.docs/'policy.md').read_bytes(),original)
        self.assertEqual(json.loads((self.docs/'metadata.json').read_text()),json.loads(metadata))
        self.assertEqual(Neo4jStore.fingerprint(),before)

    def test_approval_publishes_only_reviewed_content_and_next_ingest_is_cached(self):
        package=self.stage();self.kb.client=llm([triple('New holiday','Employee','New holiday applies to employees.')])
        result=approve_upload(self.kb,package['package'],'Alice Reviewer','Example Ltd','GB','en')
        self.assertEqual(result['status'],'approved')
        facts=self.kb.search_graph('New holiday')
        self.assertEqual(facts[0].organization,'Example Ltd');self.assertEqual(facts[0].country,'GB')
        self.kb.client.chat.completions.create.reset_mock()
        result=self.kb.ingest();self.assertEqual(result['changed_documents'],0)
        self.kb.client.chat.completions.create.assert_not_called()

    def test_commit_acknowledgement_failure_is_resolved_by_digest(self):
        package=self.stage();self.kb.client=llm([triple('New holiday','Employee','New holiday applies to employees.')])
        publish=Neo4jStore.publish
        def commit_then_disconnect(*args,**kwargs):
            publish(*args,**kwargs);raise ConnectionError('simulated lost acknowledgement')
        with patch.object(Neo4jStore,'publish',side_effect=commit_then_disconnect):
            result=approve_upload(self.kb,package['package'],'Alice Reviewer')
        self.assertEqual(result['status'],'approved')
        self.assertEqual((self.docs/'policy.md').read_text(),'New holiday applies to employees.')

    def test_crash_recovery_restores_uncommitted_install(self):
        package=self.stage();self.kb.client=llm([triple('New holiday','Employee','New holiday applies to employees.')])
        with patch.object(Neo4jStore,'publish',side_effect=RuntimeError('offline')),patch('app.rag.ingestion.recover_uploads'):
            with self.assertRaises(RuntimeError):approve_upload(self.kb,package['package'],'Alice Reviewer')
        self.assertEqual((self.docs/'policy.md').read_text(),'New holiday applies to employees.')
        recover_uploads()
        self.assertEqual((self.docs/'policy.md').read_text(),'Holiday applies to employees.')

    def test_api_ingest_is_queued_and_health_remains_responsive(self):
        def slow(**kwargs):time.sleep(.3);return {'ok':True}
        with patch('app.main.kb',return_value=self.kb),patch.object(self.kb,'ingest',side_effect=slow):
            client=TestClient(app)
            try:
                response=client.post('/api/ingest',json={'reset':True});self.assertEqual(response.status_code,202)
                start=time.monotonic();self.assertEqual(client.get('/api/health').status_code,200)
                self.assertLess(time.monotonic()-start,.25)
                self.assertEqual(self.wait(response.json()['id'])['status'],'succeeded')
            finally:client.close()

    def test_api_upload_waits_for_explicit_approval(self):
        original=(self.docs/'policy.md').read_bytes()
        client=TestClient(app)
        try:
            response=client.post('/api/upload',files={'file':('policy.md',b'New policy content','text/markdown')})
            self.assertEqual(response.status_code,202)
            job=self.wait(response.json()['id']);self.assertEqual(job['status'],'awaiting_approval')
            self.assertEqual((self.docs/'policy.md').read_bytes(),original)
            self.assertEqual(client.get('/api/jobs/'+job['id']+'/source').content,b'New policy content')
        finally:client.close()

    def test_ranked_evidence_is_not_replaced_by_long_unrelated_passage(self):
        path=self.docs/'cycle.md';path.write_text('# Cycle to Work\n\nThe maximum spending limit is £2500.\n\n'+
            'Accessories are available through the scheme, including a long list of items unrelated to the spending limit.',encoding='utf-8')
        doc=DocumentLoader.load_document(path,{'cycle.md':{'status':'approved','approved_by':'Test reviewer'}})
        triples=[dict(source='Cycle to Work',source_label='Benefit',relation='HAS_LIMIT',target='£2500',target_label='Value',
                       evidence='The maximum spending limit is £2500.',qualifiers={}),
                 dict(source='Cycle to Work',source_label='Benefit',relation='INCLUDES',target='Accessories',target_label='Equipment',
                      evidence='Accessories are available through the scheme, including a long list of items unrelated to the spending limit.',qualifiers={})]
        facts=GraphRetriever.extract(llm(triples),doc.chunks,'cycle.md',doc.metadata)
        Neo4jStore.publish(prepare_payload([('cycle.md',doc,facts)],{}),reset=False)
        found=self.kb.search_graph('What is the maximum spending limit of Cycle to Work?')
        self.assertIn('£2500',found[0].evidence)
        self.assertIn('Accessories',found[0].chunk_context)
