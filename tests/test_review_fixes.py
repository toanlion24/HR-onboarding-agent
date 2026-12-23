import copy
import json
import os
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from scripts.review_protocol import build_report,load_gold,precheck
from app.rag.answer_checks import answer_issues,grounded_excerpt
from app.rag.models import GraphFact,DocumentContent,LoadedChunk
from app.rag.graph_schema import entity,stable_id
from app.rag.graph_search import GraphSearch
from app.rag.neo4j_store import Neo4jStore,prepare_payload
from app.rag.prompts import DEFAULT_METADATA
from app.config import settings
from app.rag.service import HRKnowledgeBase


class ReviewProtocolTests(unittest.TestCase):
    def case(self,identity='holiday_notice_en'):
        g=load_gold()[0][identity]
        return {'id':identity,'kind':'supported','answer':{'answer':g['expected_answer']+' [1]',
            'sources':[{'evidence':g['source_quote']}],'retrieval':{'answer_mode':'verified_source_excerpt'}}}

    def test_fallback_and_keyword_matches_never_award_semantic_pass(self):
        c=self.case();c['answer']['answer']='Kitchen has a dishwasher [1].'
        result=precheck(c,load_gold()[0][c['id']])
        self.assertIsNone(result['answer_correct']);self.assertIsNone(result['conditions_preserved'])
        self.assertEqual(result['review_status'],'pending')

    def test_unsupported_fallback_is_not_automatically_a_correct_refusal(self):
        c=self.case();c['kind']='unsupported'
        self.assertIsNone(precheck(c,{'kind':'unsupported'})['refusal_correct'])

    def test_partial_review_has_explicit_coverage_and_no_system_accuracy(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder);raw=p/'answers.json';decisions=p/'decisions.json'
            raw.write_text(json.dumps({'cases':[self.case(),self.case('holiday_entitlement_en')]}),encoding='utf-8')
            draft=build_report(raw)
            decisions.write_text(json.dumps({'binding':draft['binding'],'reviewer':'Test reviewer','decisions':[{
                'id':'holiday_notice_en','verdict':'pass','conditions_preserved':True,'citation_supported':True,
                'critical_error':False,'scope_ok':True,'reason':'Direct test review of the complete notice clause and its condition.'}]}),encoding='utf-8')
            result=build_report(raw,decisions)
            self.assertEqual(result['metrics']['reviewed'],1);self.assertEqual(result['metrics']['pending'],1)
            self.assertIsNone(result['metrics']['system_accuracy_pct'])
            self.assertEqual(result['status'],'manual_review_pending')
            raw.write_text(raw.read_text().replace('days','years'),encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'stale decisions'):build_report(raw,decisions)

    def test_invalid_citation_cannot_be_manually_passed(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder);raw=p/'answers.json';decisions=p/'decisions.json';case=self.case()
            case['answer']['answer']='Three days [99].';raw.write_text(json.dumps({'cases':[case]}),encoding='utf-8')
            draft=build_report(raw)
            decisions.write_text(json.dumps({'binding':draft['binding'],'reviewer':'Test reviewer','decisions':[{
                'id':case['id'],'verdict':'pass','conditions_preserved':True,'citation_supported':True,
                'critical_error':False,'scope_ok':True,'reason':'This deliberately invalid pass must be rejected by the review protocol.'}]}),encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'invalid citations'):build_report(raw,decisions)


class FallbackAndUnitTests(unittest.TestCase):
    def test_legacy_automatic_approval_does_not_make_a_triple_trusted(self):
        f=GraphFact('Hiring','MANAGED_BY','Candidates','roles/example.md','Hiring MANAGED_BY Candidates',
                    evidence='Take part in hiring candidates.',review_status='approved')
        context=HRKnowledgeBase.__new__(HRKnowledgeBase)._graph_context([f])
        self.assertNotIn('Hiring MANAGED_BY Candidates',context)
        self.assertIn(f.evidence,context)

    def test_minutes_seconds_hours_and_safe_conversion(self):
        fact=GraphFact('Rule','HAS_DURATION','2 hours','p.md','Rule',evidence='The process takes 2 hours.')
        self.assertIn('unsupported_unit',answer_issues('Quá trình kéo dài 2 phút [1].',[fact]))
        self.assertEqual(answer_issues('Quá trình kéo dài 120 phút [1].',[fact]),[])
        fact.evidence='Your screen locks after 2 minutes.'
        self.assertEqual(answer_issues('Khóa màn hình sau 120 giây [1].',[fact]),[])
        self.assertIn('unsupported_unit',answer_issues('Khóa màn hình sau 2 giờ [1].',[fact]))

    def test_work_days_are_not_converted_to_hours(self):
        fact=GraphFact('A','HAS_DURATION','1 working day','p.md','A',evidence='One working day.')
        self.assertIn('unsupported_unit',answer_issues('24 giờ [1]',[fact]))

    def test_fallback_uses_relevant_source_beyond_first_two_and_preserves_citation(self):
        facts=[GraphFact('A','INCLUDES','B','121s.md','A',evidence=p) for p in [
            'Set the agenda and lead the meetings.','Take the lead over time.',
            "We use the 121s section on bob to schedule and take notes. These notes prepare annual reviews and promotions.",
            'Spend a minimum of 1 hour per month with each direct report.']]
        text=grounded_excerpt(facts,'Theo 121 Meetings, ghi lịch và ghi chú ở đâu và dùng làm gì?')
        self.assertIn('bob',text);self.assertIn('annual reviews',text);self.assertIn('[3]',text)
        text=grounded_excerpt(facts,'Theo 121 Meetings, tối thiểu bao nhiêu thời gian mỗi tháng?')
        self.assertIn('1 hour per month',text);self.assertIn('[4]',text)

    def test_context_excerpts_remain_verbatim_and_deduplicated(self):
        quote='Employees receive 12 days only after probation.'
        f=GraphFact('A','INCLUDES','B','holiday.md','A',evidence='Other detail.',chunk_context=quote)
        answer=grounded_excerpt([f,f],'How many annual leave days after probation?')
        self.assertEqual(answer.count(quote),1)


@unittest.skipUnless(os.getenv('RUN_NEO4J_TESTS')=='1','Requires isolated Neo4j')
class DateFilterTests(unittest.TestCase):
    def setUp(self):
        self.scope='hr-test-dates-'+uuid4().hex
        self.patcher=patch.object(settings,'neo4j_scope',self.scope);self.patcher.start()

    def tearDown(self):
        assert self.scope.startswith('hr-test-dates-') and settings.neo4j_scope==self.scope
        Neo4jStore.write(lambda tx:tx.run('MATCH (n:HRGraphV2 {scope:$scope}) DETACH DELETE n',scope=self.scope).consume())
        GraphSearch.clear();self.patcher.stop()

    def payload(self,version,effective=''):
        source='dates.md';text='FutureZetaLeave grants 99 days.'
        m={**DEFAULT_METADATA,'status':'approved','approved_by':'Test reviewer','version':version,'effective_from':effective}
        c=LoadedChunk(text,'document');d=DocumentContent('FutureZetaLeave','md',m,[c]);did=stable_id(source)
        cid=stable_id(did,version,'1',text)
        f={'source':entity('FutureZetaLeave','Policy'),'target':entity('99 days','Value',cid),'relation':'HAS_DURATION',
           'document_id':did,'chunk_id':cid,'chunk_index':1,'citation':'document','evidence':text,'qualifiers':{}}
        return prepare_payload([(source,d,[f])],{})

    def test_future_document_cannot_enter_through_entity_branch(self):
        Neo4jStore.publish(self.payload('future','2099-01-01'))
        self.assertEqual(GraphSearch.search('FutureZetaLeave'),[])

    def test_future_version_does_not_hide_valid_current_version(self):
        current=self.payload('current',date.today().isoformat());future=self.payload('future','2099-01-01')
        for key in ('documents','chunks','facts'):current[key]+=future[key]
        current['entities']=list({n['entity_id']:n for n in current['entities']+future['entities']}.values())
        Neo4jStore.publish(current)
        found=GraphSearch.search('FutureZetaLeave')
        self.assertTrue(found);self.assertEqual({f.version for f in found},{'current'})

    def test_future_chunk_and_quarantined_fact_are_excluded(self):
        p=self.payload('current');p['chunks'][0]['effective_from']='2099-01-01'
        Neo4jStore.publish(p);self.assertEqual(GraphSearch.search('FutureZetaLeave'),[])
        p=self.payload('current');p['facts'][0]['review_status']='quarantined'
        Neo4jStore.publish(p);self.assertEqual(GraphSearch.search('FutureZetaLeave'),[])
