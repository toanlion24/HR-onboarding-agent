import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app.rag.answer_checks import grounded_excerpt
from app.rag.evidence_selection import adjacent_facts, build_context, select_passages
from app.rag.models import GraphFact
from app.rag.retrieval_plan import Requirement
from app.rag.policy_support import candidate_coverage, fallback_candidates
from app.rag.service import HRKnowledgeBase


def fact(text, **fields):
    source_doc = fields.pop('source_doc', 'benefits/policy.md')
    return GraphFact('Policy', 'INCLUDES', 'Benefit', source_doc, 'Policy includes benefit',
                     evidence=text, **fields)


class EvidenceSelectionTests(unittest.TestCase):
    def test_fallback_rejects_unrelated_chunks_and_unanswered_facets(self):
        unrelated = fact(
            'The Made Tech Team is internally facing only.',
            source_doc='guides/it/Miro.md',
        )
        pension = fact(
            'The workplace pension scheme is run by Scottish Widows and uses contribution matching.',
            source_doc='benefits/pension_scheme.md',
        )
        car_query = 'Can I apply for an interest-free company loan to purchase a personal passenger car?'
        return_query = 'Does the pension scheme guarantee a 20% annual investment return?'
        self.assertEqual(fallback_candidates([unrelated], [SimpleNamespace(id='r1', query=car_query, purpose='')]), [])
        self.assertEqual(fallback_candidates([pension], [SimpleNamespace(id='r1', query=return_query, purpose='')]), [])

    def test_fallback_keeps_a_chunk_that_supports_the_requested_policy_facet(self):
        policy_fact = fact(
            'Please provide as much notice as you can, ideally 2 months or more, for a request to change your working patterns.',
            source_doc='benefits/flexible_working.md',
        )
        query = 'Đề nghị thay đổi lịch làm việc linh hoạt nên báo trước bao lâu?'
        selected = fallback_candidates([policy_fact], [SimpleNamespace(id='r1', query=query, purpose='')])
        self.assertEqual(selected, [policy_fact])

    def test_pre_llm_relevance_allows_a_policy_with_a_qualifier_from_another_topic(self):
        from app.rag.policy_support import candidate_coverage
        holiday = fact(
            'All team members have 38 days of leave available, pro-rated for part-time colleagues.',
            source_doc='benefits/taking_holiday.md',
        )
        req = Requirement(id='r1', query='Nhân viên bán thời gian được bao nhiêu ngày nghỉ phép năm?')
        self.assertTrue(candidate_coverage([holiday], req, require_all_facets=False))

    def test_pre_llm_relevance_does_not_apply_strict_lexical_ratio_to_known_policy(self):
        pension = fact(
            'The workplace pension scheme is run by Scottish Widows.',
            source_doc='benefits/pension_scheme.md',
        )
        req = Requirement(id='r1', query='Đơn vị nào quản lý chương trình hưu trí?')
        self.assertTrue(candidate_coverage([pension], req, require_all_facets=False))

    def test_unrelated_policy_does_not_pass_pre_llm_relevance(self):
        unrelated = fact('The Made Tech Team is internally facing only.', source_doc='guides/it/Miro.md')
        req = Requirement(id='r1', query='Does TechScheme provide a free yacht?')
        self.assertFalse(candidate_coverage([unrelated], req, require_all_facets=False))

    def test_adjacent_city_mention_does_not_ground_a_rent_allowance(self):
        job_ad = fact(
            'Office: London preferred but open to Bristol and Manchester. Remote 3-4 days per week.',
            source_doc='roles/finance_business_partner.md',
        )
        req = Requirement(id='r1', query='Made Tech có cung cấp phụ cấp tiền thuê nhà hàng tháng cho nhân viên ở London không?')
        self.assertFalse(candidate_coverage([job_ad], req, require_all_facets=False))

    def test_cycle_scheme_name_does_not_prove_electric_car_eligibility(self):
        bike = fact(
            'Made Tech have a limit of £2500 with CycleScheme which can be used to purchase a bike and accessories.',
            source_doc='benefits/cycle_to_work_scheme.md',
        )
        req = Requirement(id='r1', query='Cycle to Work có cho mua ô tô điện không?')
        self.assertFalse(candidate_coverage([bike], req, require_all_facets=False))

    def test_answer_check_fallback_keeps_a_supported_holiday_rule(self):
        holiday = fact(
            'A request can last up to 4 weeks at a time; any additional time is unpaid.',
            source_doc='benefits/taking_holiday.md',
        )
        req = Requirement(id='r1', query='Nghỉ phép quá bốn tuần liên tục có được trả lương phần vượt không?')
        self.assertEqual(fallback_candidates([holiday], [req]), [holiday])

    def test_family_eligibility_uses_explicit_self_only_evidence(self):
        bike = fact(
            'No, the items you select must be for yourself.',
            source_doc='benefits/cycle_to_work_scheme.md',
        )
        req = Requirement(id='r1', query='Tôi có thể dùng chương trình xe đạp đi làm mua xe cho người thân không?')
        self.assertEqual(fallback_candidates([bike], [req]), [bike])

    def test_return_to_work_is_not_mistaken_for_investment_return(self):
        from app.rag.policy_support import requested_facets
        req = Requirement(id='r1', query='What is the phased return schedule after maternity leave?')
        self.assertNotIn('investment_return', requested_facets(req))

    def test_multiple_requested_facets_survive_beyond_two_quotes(self):
        fs = [fact(t) for t in ('Salary is reduced proportionately.',
              'Bonus is reduced proportionately.', 'Pension contributions also reduce.',
              'A trial period is a condition of the flexible working change.')]
        text, trace = grounded_excerpt(fs, 'Explain salary, bonus, pension and conditions for flexible working.', return_trace=True)
        for index, f in enumerate(fs, 1):
            self.assertIn(f.evidence, text)
            self.assertIn(f'[{index}]', text)
        self.assertEqual(trace['method'], 'retrieval_order_source_quotes')

    def test_admitted_evidence_is_not_reranked_by_question_wording(self):
        fs = [fact('Employees receive a referral payment after 12 months.'),
              fact('Annual holiday entitlement is pro-rated on leaving.')]
        for question in ('A new paraphrase without shared tokens', 'Cách hỏi hoàn toàn khác'):
            text, trace = grounded_excerpt(fs, question, return_trace=True)
            self.assertFalse(trace['abstained'])
            for f in fs:
                self.assertIn(f.evidence, text)
            self.assertLess(text.index(fs[0].evidence), text.index(fs[1].evidence))

    def test_list_and_conditional_lead_in_are_not_detached(self):
        text = 'Work Ready\n\nOnly after completing probation:\n\n- Equipment may be purchased.\n- A receipt is required.'
        f = fact('Equipment may be purchased.', chunk_context=text)
        answer = grounded_excerpt([f], 'Work Ready equipment conditions?')
        self.assertIn('Only after completing probation:', answer)
        self.assertIn('A receipt is required.', answer)

    def test_context_deduplicates_chunks_without_renumbering_citations(self):
        text = 'Only after probation, employees may receive the travel loan.'
        a = fact('Employees may receive the travel loan.', chunk_id='same', chunk_context=text)
        b = replace(a, evidence='Only after probation.')
        context, trace = build_context([a, b])
        self.assertEqual(context.count('Surrounding source context'), 1)
        self.assertIn('[1] Fact:', context)
        self.assertIn('[2] Fact:', context)
        self.assertIn(text, context)
        self.assertEqual(trace['included_citation_ids'], [1, 2])
        context, trace = build_context([a, replace(b, version='v2')])
        self.assertEqual(trace['chunks'], 2)

    def test_context_and_excerpt_budgets_do_not_slice_source(self):
        f = fact('Equipment ' * 100, chunk_context='Only after probation. ' * 100)
        context, trace = build_context([f], max_chars=30)
        self.assertEqual(context, '')
        self.assertEqual(trace['budget_omitted_citation_ids'], [1])
        selected, _ = select_passages([f], max_chars=30)
        self.assertEqual(selected, [])

    def test_neighbours_are_bounded_pinned_reads_and_keep_original_ids(self):
        a = fact('Work Ready eligible equipment.', document_id='doc', chunk_id='c1', chunk_index=1)
        props = {'source_node': 'Work Ready', 'relation': 'EXCLUDES', 'target_node': 'Household items',
                 'chunk_id': 'c2', 'chunk_index': 2, 'evidence': 'The budget cannot cover household items.',
                 'qualifiers': '{}', 'review_status': 'type_checked'}
        query = Mock(return_value=[{'fact': props, 'source': a.source_doc, 'version': a.version,
                                   'content': 'Ineligible items: household furniture and utilities.'}])
        fs, trace = adjacent_facts([a], 'Work Ready eligible and ineligible items?', query=query)
        self.assertIs(fs[0], a)
        self.assertEqual(fs[1].chunk_id, 'c2')
        self.assertEqual(trace['added'][0]['citation_id'], 2)
        cypher = query.call_args.args[0]
        self.assertIn('scope:$scope', cypher)
        self.assertIn("d.status='approved'", cypher)
        self.assertIn("<>'quarantined'", cypher)
        self.assertIn('c.version=d.version', cypher)
        self.assertIn('effective_from', cypher)
        self.assertEqual(query.call_args.kwargs['limit'], 6)
        self.assertEqual(query.call_args.kwargs['seeds'][0]['document_id'], 'doc')

    def test_service_trace_preserves_pre_gate_output_and_selection_reason(self):
        f = fact('Employees have 12 days of annual leave.')
        kb = HRKnowledgeBase.__new__(HRKnowledgeBase)
        kb.client = Mock()
        kb.search_graph = Mock(return_value=[f])
        response = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='999 days [1]'))])
        with patch('app.rag.service.complete', return_value=(response, {})):
            result = kb.answer('How many annual leave days?')
        trace = result['retrieval']['answer_trace']
        self.assertEqual(trace['model_answer_before_checks'], '999 days [1]')
        self.assertIn('unsupported_number', trace['gate_reasons'])
        self.assertEqual(trace['fallback_reason'], 'answer_checks')
        self.assertTrue(trace['fallback_selection']['selected'])
        self.assertNotIn('999 days', result['answer'])

    def test_no_relevant_context_does_not_call_model(self):
        kb = HRKnowledgeBase.__new__(HRKnowledgeBase)
        kb.search_graph = Mock(return_value=[])
        kb._resolve_turn = Mock(return_value=(None, {'status': 'invalid_resolution'}))
        with patch('app.rag.service.complete') as complete:
            result = kb.answer('Does the company fund tuition fees?')
        complete.assert_not_called()
        self.assertEqual(result['retrieval']['answer_trace']['fallback_reason'], 'no_relevant_context')
        self.assertEqual(result['sources'], [])


if __name__ == '__main__':
    unittest.main()
