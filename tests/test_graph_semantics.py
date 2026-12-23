"""Runtime ontology and multilingual-query checks, independent of retired VN data."""
import unittest

from app.rag.text import phrase
from app.rag.models import GraphFact
from app.rag.ontology import semantic_errors
from app.rag.service import HRKnowledgeBase


class GraphSemanticsTests(unittest.TestCase):
    def test_verbatim_quotes_do_not_validate_wrong_predicates(self):
        role={'name':'Director','label':'Role'}
        for predicate,target,evidence in [
            ('HAS_AMOUNT',{'name':'SFIA 6','label':'Value'},'SFIA Level 6'),
            ('ELIGIBLE_FOR',{'name':'Feedback','label':'Benefit'},'Feedback is encouraged.'),
            ('MANAGED_BY',{'name':'Regulations','label':'Procedure'},'Comply with regulations.'),
        ]:
            source=role if predicate!='ELIGIBLE_FOR' else {'name':'Question','label':'Procedure'}
            self.assertTrue(semantic_errors(source,predicate,target,evidence))

    def test_actual_numbered_steps_and_grade_are_valid(self):
        self.assertFalse(semantic_errors({'name':'A','label':'Activity'},'NEXT_STEP',
            {'name':'B','label':'Activity'},'1. A\n2. B'))
        self.assertFalse(semantic_errors({'name':'Director','label':'Role'},'HAS_GRADE',
            {'name':'SFIA Level 6','label':'Grade'},'SFIA Level 6'))
        self.assertTrue(semantic_errors({'name':'Launch plan','label':'Procedure'},'NEXT_STEP',
            {'name':'Revised programme','label':'Procedure'},'Launch revised programme in Quarter 3'))

    def test_real_exam_amount_is_not_rejected_for_mentioning_levels(self):
        self.assertFalse(semantic_errors({'name':'AWS exam','label':'Procedure'},'HAS_AMOUNT',
            {'name':'150 USD','label':'Value'},'Chi phí thi cấp độ Associate là 150 USD.'))

    def test_accented_and_unaccented_queries_normalize_identically(self):
        for a,b in [('nghỉ phép năm','nghi phep nam'),('nghỉ thai sản','nghi thai san'),
                    ('văn phòng phẩm','van phong pham'),('BHXH bắt buộc','bhxh bat buoc')]:
            self.assertEqual(phrase(a),phrase(b))
            self.assertTrue(phrase(a))

    def test_scope_metadata_reaches_llm_context(self):
        fact=GraphFact('A','INCLUDES','B','x.md','A includes B',evidence='Example.',
                       language='en',country='GB',policy_type='company')
        context=HRKnowledgeBase.__new__(HRKnowledgeBase)._graph_context([fact])
        self.assertIn('policy_type=company',context)
        self.assertIn('Country: GB',context)
