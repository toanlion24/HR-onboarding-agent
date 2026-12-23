import unittest
from types import SimpleNamespace
from unittest.mock import Mock,patch
from app.rag.answer_checks import unsupported_addition,quoted_evidence_answer
from app.rag.models import GraphFact
from app.rag.service import HRKnowledgeBase


class AnswerChecksTests(unittest.TestCase):
    def test_does_not_add_distinct_minimum_and_company_amounts(self):
        evidence=['Mức công ty là 24 ngày.','Mức tối thiểu là 10 ngày.']
        self.assertTrue(unsupported_addition('Bạn nhận 24 ngày cộng với 10 ngày [1][2].',evidence))
        self.assertFalse(unsupported_addition('Mức công ty 24 ngày; mức tối thiểu 10 ngày [1][2].',evidence))
        self.assertFalse(unsupported_addition('Không được tự cộng thêm 24 ngày với 10 ngày.',evidence))

    def test_explicit_source_addition_is_allowed(self):
        self.assertFalse(unsupported_addition('Bạn có 18 ngày cộng thêm 2 ngày.',
                         ['Chương trình có 18 ngày cộng thêm 2 ngày nếu đủ điều kiện.']))

    def test_fallback_quotes_preserve_source_and_conditions(self):
        evidence='Nhóm đủ điều kiện có 24 ngày, không gồm lễ.'
        fact=GraphFact('A','INCLUDES','B','policy.md','fact',evidence=evidence)
        answer=quoted_evidence_answer([fact,fact])
        self.assertEqual(answer.count(evidence),1)
        self.assertIn('[1]',answer)

    def test_service_returns_quotes_instead_of_unverified_combination(self):
        facts=[GraphFact('Holiday','INCLUDES','B','benefits/taking_holiday.md','fact',evidence=e)
               for e in ('Mức công ty là 24 ngày.','Mức tối thiểu là 10 ngày.')]
        kb=HRKnowledgeBase.__new__(HRKnowledgeBase);kb.client=Mock();kb.search_graph=Mock(return_value=facts)
        response=SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='Bạn có 24 ngày cộng với 10 ngày.'))])
        with patch('app.rag.service.complete',return_value=(response,{})) as complete:
            answer=kb.answer('How many holiday days are in the separate entitlement levels?')
        complete.assert_called_once()
        self.assertEqual(answer['retrieval']['answer_mode'],'quoted_evidence')
        self.assertNotIn('24 ngày cộng với 10 ngày',answer['answer'])

    def test_service_abstains_instead_of_dumping_unrelated_fallback_context(self):
        fact = GraphFact('Miro', 'APPLIES_TO', 'all staff', 'guides/it/Miro.md', 'Miro applies to staff',
                         evidence='The Made Tech Team is internally facing only.',
                         chunk_context='The Made Tech Team is internally facing only.', score=0.91)
        kb=HRKnowledgeBase.__new__(HRKnowledgeBase);kb.client=Mock();kb.search_graph=Mock(return_value=[fact])
        response=SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='The company offers an interest-free car loan [1].'))])
        with patch('app.rag.service.complete',return_value=(response,{})):
            question='Can I apply for an interest-free company loan to purchase a personal passenger car?'
            from datetime import datetime
            result=kb._unified_graph_answer(question, [], question, datetime.now())
        self.assertEqual(result['retrieval']['answer_trace']['fallback_reason'],'insufficient_requirement_coverage')
        self.assertEqual(result['sources'],[])
        self.assertEqual(result['retrieval']['graph_facts'],[])
        self.assertNotIn('internally facing',result['answer'])
        self.assertNotIn('car loan',result['answer'])

    def test_clarification_reply_cannot_add_policy_claims(self):
        kb=HRKnowledgeBase.__new__(HRKnowledgeBase)
        result=kb._resolution_response(
            {'action':'clarify','reply':'Made Tech does not offer general personal cash loans. Which scheme?'} ,
            {'status':'resolved'},
            __import__('datetime').datetime.now(),
        )
        self.assertNotIn('does not offer',result['answer'])
        self.assertIn('nói rõ chính sách',result['answer'])

    def test_empty_first_retrieval_gets_one_bounded_query_rewrite(self):
        from datetime import datetime
        fact = GraphFact('Probation', 'HAS_REVIEW', 'Week 6',
                         'guides/line-management/probation.md', 'Probation review is in week 6',
                         evidence='This is a great time for a half way review in Week 6.', score=.9)
        kb=HRKnowledgeBase.__new__(HRKnowledgeBase);kb.client=Mock()
        kb.search_graph=Mock(side_effect=[[],[fact]])
        kb._resolve_turn=Mock(return_value=(
            {'action':'search','query':'probation halfway review week 6'}, {'status':'resolved'}
        ))
        response=SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='The halfway review takes place in Week 6 [1].'))])
        with patch('app.rag.service.complete',return_value=(response,{})):
            result=kb._unified_graph_answer(
                'Đánh giá giữa kỳ trong thời gian thử việc diễn ra khi nào?', [],
                'Đánh giá giữa kỳ trong thời gian thử việc diễn ra khi nào?', datetime.now()
            )
        self.assertEqual(kb.search_graph.call_count,2)
        kb._resolve_turn.assert_called_once()
        self.assertTrue(result['retrieval']['used_context'])

    def test_loan_clarification_does_not_assert_unsourced_company_policy(self):
        from app.rag.query_guidance import query_guidance
        kind, reply = query_guidance('Does the company offer a personal car loan?')
        self.assertEqual(kind, 'clarification')
        self.assertNotIn('does not offer', reply.lower())
        self.assertNotIn('season ticket loan', reply.lower())

    def test_flexible_working_notice_is_not_misclassified_as_leave(self):
        from app.rag.query_guidance import query_guidance
        self.assertIsNone(query_guidance('Đề nghị thay đổi lịch làm việc linh hoạt nên báo trước bao lâu?'))
