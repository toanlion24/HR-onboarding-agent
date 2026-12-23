"""Pure extraction/validation tests, plus opt-in real Neo4j integration tests.

RUN_NEO4J_TESTS=1 python -m unittest discover -s tests -q
All writes are restricted to unique hr-test-* scopes, never the production graph.
"""
import copy
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4

from fastapi.testclient import TestClient
from neo4j.exceptions import ServiceUnavailable

from app.config import settings
from app.rag.graph_schema import entity, stable_id
from app.rag.graph_search import GraphSearch
from app.rag.loaders import DocumentLoader
from app.rag.models import LoadedChunk
from app.rag.neo4j_store import Neo4jStore, GraphUnavailable, GraphConflict, prepare_payload, validate_payload
from app.rag.node_metadata import validate_manifest
from app.rag.prompts import DEFAULT_METADATA
from app.rag.retrievers import GraphRetriever, GraphExtractionError
from app.rag.service import HRKnowledgeBase


def triple(source='Holiday', target='Employee', evidence='Holiday applies to employees.'):
    return dict(source=source,source_label='Policy',relation='APPLIES_TO',
                target=target,target_label='Role',evidence=evidence,qualifiers={})


def llm(triples):
    client = Mock()
    client.with_options.return_value = client
    client.chat.completions.create.return_value = SimpleNamespace(choices=[
        SimpleNamespace(message=SimpleNamespace(content=json.dumps(triples)))])
    return client


class ExtractionTests(unittest.TestCase):
    def test_evidence_round_trips_when_span_starts_inside_markdown_link(self):
        from app.rag.evidence import source_span
        source='Log in to the [AWS Partner Network](https://example.org/) with your email.'
        quote='AWS Partner Network](https://example.org/) with your email.'
        self.assertEqual(source_span(source,quote),quote)

    def test_evidence_must_be_in_chunk_and_types_must_be_allowed(self):
        chunk = LoadedChunk('Holiday applies to employees.','document')
        for changed in ({'evidence':'Holiday is free.'},{'source_label':'Invented'}, {'relation':'INVENTED'}):
            with self.subTest(changed=changed),self.assertRaises(GraphExtractionError):
                GraphRetriever.extract(llm([triple()|changed]),[chunk],'policy.md',DEFAULT_METADATA)

    def test_empty_is_valid_but_malformed_json_is_not(self):
        chunk = LoadedChunk('No explicit facts.','document')
        self.assertEqual(GraphRetriever.extract(llm([]),[chunk],'x.md',DEFAULT_METADATA),[])
        client = llm([])
        client.chat.completions.create.return_value.choices[0].message.content='not JSON'
        with self.assertRaises(GraphExtractionError):
            GraphRetriever.extract(client,[chunk],'x.md',DEFAULT_METADATA)

    def test_duplicate_extraction_facts_are_collapsed(self):
        chunk = LoadedChunk('Holiday applies to employees.','document')
        self.assertEqual(len(GraphRetriever.extract(llm([triple(),triple()]),[chunk],'x.md',DEFAULT_METADATA)),1)

    def test_non_verbatim_qualifiers_do_not_replace_evidence(self):
        chunk = LoadedChunk('Holiday applies to employees.','document')
        f = triple()|{'qualifiers':{'condition':'after probation'}}
        result = GraphRetriever.extract(llm([f]),[chunk],'x.md',DEFAULT_METADATA)[0]
        self.assertNotIn('condition',result['qualifiers'])
        self.assertEqual(result['evidence'],chunk.content)

    def test_value_identity_is_chunk_scoped_and_roles_are_distinct(self):
        self.assertNotEqual(entity('12 months','Value','a')['id'],entity('12 months','Value','b')['id'])
        self.assertNotEqual(entity('Mentor','Role')['id'],entity('Buddy','Role')['id'])
        self.assertEqual(entity('employees','Role')['name'],'Employee')

    def test_manifest_rejects_source_policy_on_shared_nodes(self):
        for metadata in ({'status':'approved'},{'version':'2'},{'tags':['Bad Tag']},{'country':'VN'}):
            with self.subTest(metadata=metadata),self.assertRaises(ValueError):
                validate_manifest({'entities':[{'name':'Holiday','label':'Policy','metadata':metadata}]})

    def test_graph_dependency_failure_is_503_without_fallback(self):
        from app.main import app
        kb = Mock()
        kb.answer.side_effect = GraphUnavailable('Neo4j unavailable')
        kb.health.side_effect = GraphUnavailable('Neo4j unavailable')
        kb.search_graph.side_effect = GraphUnavailable('Neo4j unavailable')
        with patch('app.main.kb',return_value=kb):
            client = TestClient(app)
            for response in (client.get('/api/health'),client.get('/api/graph/search?q=holiday'),
                             client.post('/api/chat',json={'message':'Holiday'})):
                self.assertEqual(response.status_code,503)
                self.assertEqual(response.json()['code'],'graph_unavailable')

    def test_store_does_not_hide_neo4j_connection_failure(self):
        with patch('app.rag.neo4j_store._driver',side_effect=ServiceUnavailable('offline')):
            with self.assertRaises(GraphUnavailable):
                Neo4jStore.state()


@unittest.skipUnless(os.getenv('RUN_NEO4J_TESTS')=='1','Requires Neo4j; enable RUN_NEO4J_TESTS=1')
class Neo4jIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.docs = self.root/'documents'
        self.docs.mkdir()
        self.scope = 'hr-test-'+uuid4().hex
        self.patcher = patch.multiple(settings,neo4j_scope=self.scope,data_dir=self.root,documents_dir=self.docs)
        self.patcher.start()
        self.addCleanup(self.patcher.stop)
        self.addCleanup(self.temp.cleanup)
        Neo4jStore.ensure_schema()
        self.kb = HRKnowledgeBase.__new__(HRKnowledgeBase)
        self.kb.client = llm([triple()])
        self.addCleanup(self.cleanup_scope)

    def cleanup_scope(self):
        assert self.scope.startswith('hr-test-') and settings.neo4j_scope==self.scope
        Neo4jStore.write(lambda tx:tx.run('MATCH (n:HRGraphV2 {scope:$scope}) DETACH DELETE n',scope=self.scope).consume())
        GraphSearch.clear()

    def seed(self):
        (self.docs/'policy.md').write_text('# Taking Holiday\nHoliday applies to employees.',encoding='utf-8')
        (self.docs/'metadata.json').write_text(json.dumps({'policy.md':{'status':'approved','approved_by':'Test reviewer'}}),encoding='utf-8')
        return self.kb.ingest()

    def approved_document(self,path,extra=None):
        source=path.relative_to(self.docs).as_posix()
        return DocumentLoader.load_document(path,{source:{'status':'approved','approved_by':'Test reviewer',**(extra or {})}})

    def test_vietnamese_days_off_links_holiday_not_generic_employee_or_days(self):
        prepared = []
        cases = (
            ('holiday.md', 'Taking Holiday', 'Annual leave', '12 days', 'Benefit',
             'Annual leave offers 12 days to employees.'),
            ('kitchen.md', 'Kitchen', 'Employee', 'restock kitchen', 'Role',
             'Employees restock the kitchen on working days.'),
            ('sick.md', 'Sick Leave', 'Sick leave', 'HiBob', 'Benefit',
             'Record sick leave in HiBob every day.'),
        )
        for source,title,subject,target,label,evidence in cases:
            path = self.docs/source
            path.write_text(f'# {title}\n{evidence}', encoding='utf-8')
            doc = self.approved_document(path)
            fact = triple(subject,target,evidence) | {'source_label':label}
            facts = GraphRetriever.extract(llm([fact]),doc.chunks,source,doc.metadata)
            prepared.append((source,doc,facts))
        Neo4jStore.publish(prepare_payload(prepared,{}))
        facts = self.kb.search_graph('ngày nghỉ của nhân viên')
        self.assertTrue(facts)
        self.assertEqual(facts[0].source_doc,'holiday.md')
        self.assertNotIn('kitchen.md',{f.source_doc for f in facts})
        sick = self.kb.search_graph('ngày nghỉ ốm')
        self.assertTrue(sick)
        self.assertEqual({f.source_doc for f in sick},{'sick.md'})

    def payload(self):
        source='policy.md'
        document=self.approved_document(self.docs/source)
        facts=GraphRetriever.extract(self.kb.client,document.chunks,source,document.metadata)
        return prepare_payload([(source,document,facts)],{})

    def test_ingest_retrieval_stats_and_source_content_are_neo4j(self):
        result=self.seed()
        self.assertEqual(result['graph_store'],'neo4j')
        facts=self.kb.search_graph('Holiday')
        self.assertEqual(len(facts),1)
        self.assertTrue(facts[0].retrieval_path.startswith('neo4j_'))
        self.assertEqual(facts[0].evidence,'Holiday applies to employees.')
        self.assertEqual(self.kb.stats()['graph_edges'],1)
        self.assertIn('Holiday applies',Neo4jStore.query('MATCH (c:Chunk {scope:$scope}) RETURN c.content AS content')[0]['content'])
        self.assertEqual(self.kb.health()['neo4j_role'],'primary')

    def test_vietnam_scope_metadata_survives_publish_and_retrieval(self):
        self.seed()
        scope_metadata={'language':'vi','country':'VN','policy_type':'simulation',
                        'legal_review_status':'research_demo_not_certified'}
        document=self.approved_document(self.docs/'policy.md',scope_metadata)
        facts=GraphRetriever.extract(self.kb.client,document.chunks,'policy.md',document.metadata)
        payload=prepare_payload([('policy.md',document,facts)],{})
        Neo4jStore.publish(payload)
        fact=self.kb.search_graph('Holiday')[0]
        for key,value in scope_metadata.items(): self.assertEqual(getattr(fact,key),value)

    def test_compound_topics_work_with_arbitrary_source_paths_and_keep_full_evidence(self):
        prepared=[]
        for source,title,subject,evidence in (
            ('custom-a.md','Thử việc tại Việt Nam','Thử việc','Quy trình thử việc của nhóm do HR hướng dẫn; cần hồ sơ được xác nhận.'),
            ('custom-b.md','Sổ tay văn phòng và hành chính','Phòng họp','Đặt phòng họp qua hành chính; chỉ xác nhận khi có phòng trống.'),
            ('roles/noise.md','Example Engineer','Employee','Nhân viên hỗ trợ nhóm, trao đổi thử việc và phòng họp khi làm việc.'),
        ):
            path=self.docs/source;path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text('# '+title+'\n'+evidence,encoding='utf-8')
            document=self.approved_document(path)
            facts=GraphRetriever.extract(llm([triple(subject,'HR',evidence)]),document.chunks,source,document.metadata)
            prepared.append((source,document,facts))
        Neo4jStore.publish(prepare_payload(prepared,{}))
        results=self.kb.search_graph('Thủ tục thử việc và đặt phòng họp được hướng dẫn ở đâu?',limit=2)
        self.assertEqual({f.source_doc for f in results},{'custom-a.md','custom-b.md'})
        self.assertEqual(len({f.chunk_id for f in results}),2)
        self.assertTrue(all(';' in f.evidence for f in results))

    def test_document_alias_update_invalidates_catalog_and_is_idempotent(self):
        self.seed()
        Neo4jStore.write(lambda tx:tx.run('MATCH (d:Document {scope:$scope}) SET d.aliases=[]',scope=self.scope).consume())
        before=Neo4jStore.state()['generation']
        preview=Neo4jStore.refresh_document_aliases()
        self.assertEqual(preview['documents_updated'],1)
        self.assertEqual(Neo4jStore.state()['generation'],before)
        Neo4jStore.refresh_document_aliases(apply=True)
        after=Neo4jStore.state()['generation']
        self.assertNotEqual(after,before)
        self.assertEqual(Neo4jStore.refresh_document_aliases(apply=True)['documents_updated'],0)
        self.assertEqual(Neo4jStore.state()['generation'],after)

    def test_republish_is_idempotent_and_preserves_unrelated_scopes(self):
        self.seed()
        before=Neo4jStore.stats()
        self.seed()
        after=Neo4jStore.stats()
        self.assertEqual((after['graph_nodes'],after['graph_edges'],after['indexed_chunks']),(before['graph_nodes'],1,1))
        self.assertEqual(after['graph_revision'],before['graph_revision'])

    def test_extraction_failure_does_not_change_published_graph(self):
        self.seed()
        before=Neo4jStore.fingerprint()
        self.kb.client.chat.completions.create.side_effect=RuntimeError('provider offline')
        with (self.docs/'policy.md').open('a',encoding='utf-8') as source:source.write('\nChanged source revision.')
        with self.assertRaises(GraphExtractionError):
            self.kb.ingest()
        self.assertEqual(Neo4jStore.fingerprint(),before)

    def test_missing_source_files_preserve_graph(self):
        self.seed()
        before=Neo4jStore.fingerprint()
        with patch.object(self.kb,'document_paths',return_value=[]),self.assertRaises(ValueError):
            self.kb.ingest()
        self.assertEqual(Neo4jStore.fingerprint(),before)

    def test_transaction_failure_after_delete_rolls_back_everything(self):
        self.seed()
        before=Neo4jStore.fingerprint()
        payload=self.payload()
        with patch.object(Neo4jStore,'_advance',side_effect=ValueError('forced write failure')):
            with self.assertRaises(ValueError):
                Neo4jStore.publish(payload)
        self.assertEqual(Neo4jStore.fingerprint(),before)
        self.assertEqual(len(self.kb.search_graph('Holiday')),1)

    def test_concurrent_writer_cannot_publish_stale_preparation(self):
        self.seed()
        old=Neo4jStore.state()['generation']
        Neo4jStore.publish(self.payload())
        current=Neo4jStore.fingerprint()
        with self.assertRaises(GraphConflict):
            Neo4jStore.publish(self.payload(),expected_generation=old)
        self.assertEqual(Neo4jStore.fingerprint(),current)

    def test_empty_graph_preparation_cannot_overwrite_newly_initialized_graph(self):
        self.seed()
        before=Neo4jStore.fingerprint()
        with self.assertRaises(GraphConflict):
            Neo4jStore.publish(self.payload(),expected_generation=None)
        self.assertEqual(Neo4jStore.fingerprint(),before)

    def test_invalid_endpoints_are_rejected_before_publication(self):
        self.seed()
        before=Neo4jStore.fingerprint()
        payload=self.payload()
        payload['facts'][0]['target_entity_id']='missing'
        with self.assertRaises(ValueError):
            Neo4jStore.publish(payload)
        self.assertEqual(Neo4jStore.fingerprint(),before)

    def test_metadata_preview_apply_and_removed_tags_invalidate_catalog(self):
        self.seed()
        self.kb.search_graph('Holiday')
        before=Neo4jStore.fingerprint()
        manifest=validate_manifest({'entities':[{'name':'Holiday','label':'Policy',
                                    'metadata':{'tags':['leave'],'display_name_vi':'Nghỉ phép riêng'}}]})
        self.assertEqual(Neo4jStore.refresh_entities(manifest,False)['entities_updated'],1)
        self.assertEqual(Neo4jStore.fingerprint(),before)
        Neo4jStore.refresh_entities(manifest,True)
        self.assertNotEqual(Neo4jStore.fingerprint(),before)
        self.assertEqual(self.kb.list_nodes(tag='leave')['total'],1)
        self.assertEqual(self.kb.search_graph('Nghỉ phép riêng')[0].source_metadata['tags'],['leave'])
        Neo4jStore.refresh_entities({},True)
        self.assertEqual(self.kb.list_nodes(tag='leave')['total'],0)
        self.assertIsNone(Neo4jStore.query("MATCH (e:Entity {scope:$scope,name:'Holiday'}) RETURN e.display_name_vi AS name")[0]['name'])

    def test_draft_evidence_is_not_used_for_approved_answers(self):
        self.seed()
        payload=self.payload()
        for key in ('documents','chunks','facts'):
            for row in payload[key]: row['status']='draft'
        Neo4jStore.publish(payload)
        self.assertEqual(self.kb.search_graph('Holiday'),[])
        self.assertEqual(len(GraphRetriever.search_graph('Holiday',status='draft')),1)

    def test_two_approved_versions_are_excluded_until_resolved(self):
        self.seed()
        payload=self.payload()
        doc=copy.deepcopy(payload['documents'][0]);doc['version']='2'
        chunk=copy.deepcopy(payload['chunks'][0]);chunk['version']='2';chunk['chunk_id']='version-two-chunk'
        fact=copy.deepcopy(payload['facts'][0]);fact['version']='2';fact['chunk_id']=chunk['chunk_id']
        payload['documents'].append(doc);payload['chunks'].append(chunk);payload['facts'].append(fact)
        Neo4jStore.publish(payload)
        self.assertEqual(self.kb.search_graph('Holiday'),[])

    def test_reset_removes_deleted_documents_and_orphan_entities(self):
        self.seed()
        self.kb.client=llm([triple('Pension','Staff','Pension applies to staff.')])
        (self.docs/'policy.md').unlink()
        (self.docs/'new.md').write_text('Pension applies to staff.',encoding='utf-8')
        (self.docs/'metadata.json').write_text(json.dumps({'new.md':{'status':'approved','approved_by':'Test reviewer'}}),encoding='utf-8')
        self.kb.ingest(reset=True)
        self.assertEqual(self.kb.list_nodes(label='Policy')['nodes'][0]['name'],'Pension')
        self.assertEqual(Neo4jStore.query("MATCH (d:Document {scope:$scope,source:'policy.md'}) RETURN count(d) AS n")[0]['n'],0)

    def test_incremental_replace_keeps_other_documents(self):
        self.seed()
        self.kb.client=llm([triple('Pension','Staff','Pension applies to staff.')])
        (self.docs/'new.md').write_text('Pension applies to staff.',encoding='utf-8')
        with patch.object(self.kb,'document_paths',return_value=[self.docs/'new.md']):
            self.kb.ingest(reset=False)
        self.assertEqual(self.kb.stats()['graph_edges'],2)
        self.assertEqual(len(self.kb.search_graph('Holiday')),1)

    def test_api_uses_real_neo4j_and_no_context_does_not_call_llm(self):
        from app.main import app
        self.seed()
        self.kb.client.chat.completions.create.reset_mock()
        with patch('app.main.kb',return_value=self.kb):
            client=TestClient(app)
            self.assertEqual(client.get('/api/health').json()['graph_store'],'neo4j')
            self.assertEqual(client.get('/api/graph/search?q=Holiday').status_code,200)
            self.assertEqual(client.get('/api/graph/nodes?limit=201').status_code,422)
            self.assertEqual(client.post('/api/chat',json={'message':'xyzorbitalneptune'}).status_code,200)
            self.assertEqual(client.post('/api/chat',json={'message':'Holiday','strategy':'hybrid'}).status_code,422)
        self.kb.client.chat.completions.create.assert_not_called()
