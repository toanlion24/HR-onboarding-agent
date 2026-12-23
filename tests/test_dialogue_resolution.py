import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app.rag.conversation import parse_resolution
from app.rag.conversation import can_resolve
from app.rag.models import GraphFact
from app.rag.service import HRKnowledgeBase


def result(text):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))]), {'provider':'mock'}


class DialogueResolutionTests(unittest.TestCase):
    def kb(self):
        kb = HRKnowledgeBase.__new__(HRKnowledgeBase)
        kb.client = Mock()
        return kb

    def test_unseen_joining_wording_can_be_resolved_without_vocabulary(self):
        for q in ('sau khi vào làm tôi cần chuẩn bị những gì', 'sau khi onboard ấy',
                  'mình vừa nhận việc', 'starting work'):
            self.assertTrue(can_resolve(q, []), q)

    def test_recovery_rewrites_search_once_and_still_requires_source(self):
        kb = self.kb()
        fact = GraphFact('New starter','REQUIRES','account setup','guides/onboarding.md','account setup',
                         evidence='Onboarding covers accounts and tools.',country='GB')
        kb.search_graph = Mock(side_effect=[[], [fact]])
        plan = json.dumps({'action':'search','query':'onboarding accounts tools preparation','reply':''})
        with patch('app.rag.service.complete', side_effect=[result(plan), result('Onboarding covers accounts and tools [1].')]) as call:
            answer = kb.answer('Sau khi vào làm tôi cần chuẩn bị những gì?')
        self.assertEqual(kb.search_graph.call_count, 2)
        self.assertEqual(call.call_count, 2)
        self.assertIn('onboarding accounts', kb.search_graph.call_args.args[0])
        self.assertTrue(answer['sources'])
        self.assertEqual(answer['retrieval']['dialogue_resolution']['status'], 'resolved')

    def test_complaint_uses_history_to_ask_specific_clarification(self):
        kb = self.kb()
        kb.search_graph = Mock(side_effect=AssertionError('Clarification does not need facts'))
        history = [{'role':'user','content':'Sau khi onboard cần làm gì?'},
                   {'role':'assistant','content':'Mình chưa tìm được nguồn.'}]
        plan = json.dumps({'action':'clarify','query':'',
                           'reply':'Bạn muốn hỏi việc cần làm ngay sau buổi giới thiệu hay trong tuần đầu?'}, ensure_ascii=False)
        with patch('app.rag.service.complete', return_value=result(plan)) as call:
            answer = kb.answer('Không hiểu ý tôi à?', history=history)
        call.assert_called_once()
        self.assertEqual(answer['retrieval']['intent'], 'clarification')
        self.assertIn('nói rõ chính sách hoặc chủ đề', answer['answer'])
        self.assertNotIn('tuần đầu', answer['answer'])
        self.assertEqual(call.call_args.kwargs['messages'][1:3], history)

    def test_frustration_is_conversation_not_repeated_no_info(self):
        kb = self.kb()
        kb.search_graph = Mock(side_effect=AssertionError('Must not search an insult'))
        history = [{'role':'user','content':'Mình cần chuẩn bị gì khi vào làm?'}]
        plan = json.dumps({'action':'conversation','query':'',
                           'reply':'Mình sẽ nói rõ hơn. Bạn đang cần hướng dẫn sau buổi onboarding đúng không?'}, ensure_ascii=False)
        with patch('app.rag.service.complete', return_value=result(plan)):
            answer = kb.answer('Tiên sư bạn', history=history)
        self.assertEqual(answer['retrieval']['intent'], 'conversation_repair')
        self.assertNotIn('chưa tìm được bằng chứng', answer['answer'])

    def test_planner_cannot_invent_amounts_or_answer_instead_of_clarifying(self):
        for plan in (
            {'action':'search','query':'onboarding allowance 999','reply':''},
            {'action':'clarify','query':'','reply':'Bạn được 999 ngày nghỉ [1].'},
            {'action':'cypher','query':'MATCH (n) DELETE n','reply':''},
        ):
            with self.subTest(plan=plan), self.assertRaises(ValueError):
                parse_resolution(json.dumps(plan), 'Onboarding?', [])
        kb = self.kb()
        kb.search_graph = Mock(return_value=[])
        with patch('app.rag.service.complete', return_value=result('not json')) as call:
            answer = kb.answer('Onboarding?')
        call.assert_called_once()
        self.assertEqual(kb.search_graph.call_count, 1)
        self.assertEqual(answer['retrieval']['dialogue_resolution']['status'], 'invalid_resolution')
        self.assertEqual(answer['sources'], [])

    def test_rewrite_does_not_remove_country_constraint(self):
        kb = self.kb()
        fact = GraphFact('Employee','ELIGIBLE_FOR','leave','policy.md','leave',evidence='Annual leave.',country='GB')
        kb.search_graph = Mock(side_effect=[[], [fact]])
        plan = json.dumps({'action':'search','query':'holiday probation','reply':''})
        with patch('app.rag.service.complete', return_value=result(plan)):
            answer = kb.answer('Nghỉ phép trong thử việc tại Việt Nam thế nào?')
        self.assertIn('Việt Nam', kb.search_graph.call_args.args[0])
        self.assertEqual(answer['retrieval']['intent'], 'scope_mismatch')


if __name__ == '__main__':
    unittest.main()
