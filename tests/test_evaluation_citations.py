import unittest
from scripts.evaluation_common import extract_citation_ids


class EvaluationCitationTests(unittest.TestCase):
    def test_grouped_citations_do_not_hide_extra_or_invalid_indices(self):
        self.assertEqual(extract_citation_ids('Claim [1], scope [1, 6], bad [2,999]'), [1,1,6,2,999])

    def test_unicode_and_standard_citations_have_same_indices(self):
        self.assertEqual(extract_citation_ids('Claim 【3】 and [4] plus 【5, 6】'), [3,4,5,6])

    def test_text_without_citations_is_not_scored_as_an_index(self):
        self.assertEqual(extract_citation_ids('85% and 60 days [policy]'), [])
