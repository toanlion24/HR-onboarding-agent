"""Comprehensive tests for systemic fixes across retrieval, answer checks, and query guidance."""
import unittest
from types import SimpleNamespace

from app.rag.answer_checks import _numbers, _quantities, answer_issues, _excerpt, quoted_evidence_answer
from app.rag.text import phrase, terms
from app.rag.models import GraphFact
from app.rag.query_guidance import query_guidance


class SystemicFixesTests(unittest.TestCase):
    def test_month_mapping_allows_vietnamese_month_translation(self):
        """English month names in evidence must cover Vietnamese numeric month references."""
        evidence = "All team members have 38 days of leave available between June and May."
        fact = GraphFact('team members', 'ELIGIBLE_FOR', '38 days of leave', 'benefits/taking_holiday.md', 'fact',
                         evidence=evidence, chunk_context=evidence)
        answer = "Nhân viên Made Tech được hưởng 38 ngày nghỉ phép và chu kỳ tính từ tháng 6 đến tháng 5 [1]."
        issues = answer_issues(answer, [fact])
        self.assertEqual(issues, [])

    def test_negation_does_not_exempt_unsupported_amounts(self):
        """Negation must not disable grounding checks for the entire claim."""
        fact = GraphFact('Made Tech', 'PROVIDES', 'benefits', 'company/benefits.md', 'fact',
                         evidence="Made Tech provides comprehensive benefits to all UK employees.",
                         chunk_context="Made Tech provides comprehensive benefits to all UK employees.")

        # Refusal statement mentioning ungrounded premise (10 triệu VND / 100%)
        refusal_answer = "Chính sách của Made Tech tại Anh không có khoản trợ cấp tiền thuê nhà 10 triệu đồng mỗi tháng [1]."
        issues = answer_issues(refusal_answer, [fact])
        self.assertIn('unsupported_number', issues)

        refusal_tuition = "Công ty không có chính sách tài trợ 100% học phí thạc sĩ toàn thời gian tại nước ngoài [1]."
        issues_tuition = answer_issues(refusal_tuition, [fact])
        self.assertIn('unsupported_number', issues_tuition)

        # Affirmative assertion of ungrounded premise MUST still fail
        affirmative_answer = "Công ty Made Tech hỗ trợ trợ cấp tiền thuê nhà 10 triệu đồng mỗi tháng [1]."
        aff_issues = answer_issues(affirmative_answer, [fact])
        self.assertIn('unsupported_number', aff_issues)

    def test_mixed_negative_and_affirmative_claims_keep_numeric_checks(self):
        evidence = 'Employees have 38 days of annual leave.'
        fact = GraphFact('Employees', 'ELIGIBLE_FOR', 'annual leave', 'policy.md',
                         'fact', evidence=evidence, chunk_context=evidence)
        for answer in (
            'The company does not provide housing but provides 999 days of annual leave [1].',
            'Công ty không hỗ trợ nhà ở nhưng cấp 999 ngày nghỉ phép [1].',
        ):
            with self.subTest(answer=answer):
                issues = answer_issues(answer, [fact])
                self.assertIn('unsupported_number', issues)
                self.assertIn('unsupported_unit', issues)
        self.assertEqual(answer_issues(
            'The company does not provide housing but provides 38 days of annual leave [1].',
            [fact]), [])

    def test_excerpt_deduplication_and_bullet_splitting(self):
        """Passage splitting must handle markdown bullets and avoid duplicating identical text."""
        chunk = (
            "## Notice guidance\n\n"
            "* For 2 days** – you must give at least 1 week notice\n"
            "* For up to 1 week** – you must give 2 weeks notice\n"
            "* For greater than 1 week and up to 2 weeks** – you must give 4 weeks notice\n"
            "* For greater than 2 weeks** – you must give 3 months notice\n"
        )
        fact1 = GraphFact('holiday', 'REQUIRES', '1 week notice', 'benefits/taking_holiday.md', 'fact',
                          evidence="For 2 days** – you must give at least 1 week notice",
                          chunk_context=chunk)
        fact4 = GraphFact('holiday', 'REQUIRES', '3 months notice', 'benefits/taking_holiday.md', 'fact',
                          evidence="For greater than 2 weeks** – you must give 3 months notice",
                          chunk_context=chunk)

        q = "Nếu muốn xin nghỉ phép kéo dài trên 2 tuần liên tục, nhân viên Made Tech phải báo trước tối thiểu bao lâu?"
        excerpt = _excerpt([fact1, fact4], q, "Nguồn liên quan:")
        self.assertIn("3 months notice", excerpt)
        # Verify no passage is duplicated
        lines = [line.strip() for line in excerpt.splitlines() if line.startswith('>')]
        self.assertEqual(len(lines), len(set(lines)))

    def test_empty_retrieval_stays_empty_in_fallback(self):
        excerpt = _excerpt([], 'Câu hỏi với cách diễn đạt mới', 'Nguồn:')
        self.assertIn('Chưa xác định được đoạn nguồn đủ liên quan', excerpt)

    def test_normalization_has_no_synthetic_topic_tokens(self):
        for question in ('lương hưu', 'làm việc bốn ngày', 'Work Ready'):
            self.assertTrue(terms(question))
            self.assertFalse(any(t.startswith('@') for t in terms(question)))

    def test_query_guidance_disambiguation(self):
        """Underspecified queries must prompt for clarification, specific queries must pass through."""
        # Ambiguous loan -> clarification
        res, msg = query_guidance("Công ty có cho nhân viên vay tiền không?")
        self.assertEqual(res, "clarification")
        self.assertIn("chưa có căn cứ để kết luận", msg)
        self.assertNotIn("Season Ticket Loan", msg)
        self.assertNotIn("Cycle to Work", msg)

        # Specific loan -> passes through (None)
        res_specific = query_guidance("Hạn mức vay tiền mua vé mùa theo Season Ticket Loan là bao nhiêu?")
        self.assertIsNone(res_specific)

        # Ambiguous equipment -> clarification
        res_eq, msg_eq = query_guidance("How much money can I spend on equipment?")
        self.assertEqual(res_eq, "clarification")
        self.assertIn("Which equipment programme", msg_eq)
        self.assertNotIn("Work Ready", msg_eq)
        self.assertNotIn("TechScheme", msg_eq)

        # Specific equipment -> passes through (None)
        res_eq_spec = query_guidance("What is the budget for Work Ready allowance?")
        self.assertIsNone(res_eq_spec)


if __name__ == '__main__':
    unittest.main()
