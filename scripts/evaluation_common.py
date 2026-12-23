"""Storage-independent gold evidence checks; never retrieves using gold answers."""
import unicodedata
import json
import re
from app.rag.evidence import source_span


def evaluation_datasets(documents):
    # Active corpus is the original English handbook. Retired VN fixtures are
    # deliberately not selected from document metadata.
    return [('regression','graph_retrieval_gold.json'),('holdout','graph_retrieval_holdout.json')]


def normalized_text(text):
    return ' '.join(unicodedata.normalize('NFKC',text).casefold().split())


def extract_citation_ids(text):
    """Read individual and comma-grouped citations without discarding bad indices."""
    matches=re.finditer(r'\[(\d+(?:\s*,\s*\d+)*)\]|【(\d+(?:\s*,\s*\d+)*)】',text)
    return [int(value) for match in matches for value in (match.group(1) or match.group(2)).split(',')]


def supports(case, fact):
    return fact['source_doc']==case['document'] and all(
        normalized_text(term) in normalized_text(fact['evidence']) for term in case['evidence_terms'])


def validate_gold(cases, documents):
    if not cases or len({c['id'] for c in cases})!=len(cases):
        raise ValueError('Question IDs must be unique and nonempty')
    for case in cases:
        if case['kind']=='supported':
            source_span((documents/case['document']).read_text(encoding='utf-8'),case['source_quote'])
            if not all(normalized_text(t) in normalized_text(case['source_quote']) for t in case['evidence_terms']):
                raise ValueError('Gold terms are not in the cited passage')
