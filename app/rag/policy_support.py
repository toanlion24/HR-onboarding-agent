"""Deterministic policy/facet screening, not semantic entailment or HR approval."""
import re
from dataclasses import replace
from functools import lru_cache
from pathlib import PurePosixPath

from .text import FOLDED_STOP, contains, phrase
from .topics import DOCUMENT_TOPICS, TOPIC_PHRASES

# Reuse the corpus vocabulary; these are names only, never answers or thresholds.
_POLICIES = []
for names, topics in DOCUMENT_TOPICS:
    variants = {phrase(name) for name in names}
    for topic in topics:
        variants.update(phrase(alias) for alias in TOPIC_PHRASES.get(topic, ()))
    for name in names:
        if ' with ' in name:
            variants.add(phrase(name.split(' with ')[-1]))
            variants.add(phrase(name.split(' with ')[0]))
    _POLICIES.append((phrase(names[0]), variants))

FACETS = {
    'approval': r'\b(?:approv\w*|sign off|signs off|phe duyet|xet duyet|ai duyet|nguoi duyet|tham quyen)\b',
    'amount': r'\b(?:amount|limit|maximum|budget|rate|cost|han muc|muc vay|toi da|bao nhieu|how much|how many)\b',
    'duration': r'\b(?:duration|how long|notice|bao lau|thoi gian|bao truoc|ky han)\b',
    'condition': r'\b(?:conditions?|prerequisites?|eligib\w*|probation|dieu kien|thu viec)\b',
    'schedule': r'\b(?:when|vao luc|luc nao|khi nao|thu may|thoi diem|halfway review|half way review|midway review)\b',
    'work_pattern': r'\b(?:compressed hours?|reduced hours?|working pattern|compressed working|don gio|gio lam viec nen)\b',
    'item_use': r'\b(?:can i (?:use|buy)|can .*?(?:used|bought)|support .*?(?:buy|purchase)|used to (?:buy|purchase)|(?:does|do|is|are|can|may)\b.*\b(?:provide|offer|include|cover|reimburse|allow|buy|use)\b|(?:cover|reimburse)\w*|eligible for|co the (?:dung|mua)|co cho mua|co cho phep mua|dung de mua|mua .* duoc khong)\b',
    'investment_return': r'\b(?:investment returns?|investment performance|annual (?:investment )?returns?|guaranteed returns?|loi nhuan dam bao|bao dam loi nhuan|lai suat cam ket)\b',
}
_GENERIC = {'policy', 'scheme', 'employee', 'employees', 'company', 'made', 'tech',
            'approval', 'approve', 'approves', 'approver', 'authority', 'amount',
            'limit', 'maximum', 'budget', 'duration', 'conditions', 'condition',
            'prerequisites', 'eligibility', 'entitlement', 'query', 'test',
            'allowance', 'allowances', 'subsidy', 'subsidies', 'monthly', 'free'}
_SPECIFIC_PROGRAMS = {
    'work_ready': ('work ready', 'work-ready', 'work ready allowance'),
    'techscheme': ('techscheme', 'tech scheme'),
    'cycle_to_work': ('cycle to work', 'cyclescheme'),
    'season_ticket_loan': ('season ticket loan',),
}


def _specific_programs(text):
    folded = phrase(text)
    return {name for name, aliases in _SPECIFIC_PROGRAMS.items()
            if any(contains(folded, phrase(alias)) for alias in aliases)}


@lru_cache(maxsize=32768)
def policy_keys(text):
    folded = phrase(text)
    return frozenset(key for key, variants in _POLICIES if any(contains(folded, v) for v in variants))


def meaningful_words(text):
    return {w for w in phrase(text).split() if w not in FOLDED_STOP | _GENERIC
            and len(w) > 2 and not w.isdigit()}


def fact_matches_policy(fact, req):
    """A matching facet alone never establishes the requested policy."""
    if not fact.evidence.strip() or fact.review_status == 'quarantined' or fact.status != 'approved':
        return False
    requested_programs = _specific_programs(req.query)
    fact_programs = _specific_programs(fact.evidence + ' ' + fact.source_node + ' ' + fact.target_node)
    if not fact_programs:
        fact_programs = _specific_programs(PurePosixPath(fact.source_doc).stem.replace('_', ' '))
    if requested_programs and fact_programs and not requested_programs.intersection(fact_programs):
        return False
    wanted = policy_keys(req.query)
    explicit = policy_keys(fact.evidence + ' ' + fact.source_node + ' ' + fact.target_node)
    source = policy_keys(PurePosixPath(fact.source_doc).stem.replace('_', ' '))
    if wanted:
        # Explicitly another policy cannot borrow the source filename's subject.
        if explicit and not wanted.intersection(explicit):
            return False
        if wanted.intersection(explicit | source):
            return True
        return False
    return True


def requested_facets(req):
    text = phrase(req.query + ' ' + req.purpose)
    return {facet for facet, pattern in FACETS.items() if re.search(pattern, text)}


def facet_supported(fact, req, facet):
    if not fact_matches_policy(fact, req):
        return False
    wanted = policy_keys(req.query)
    for sentence in re.split(r'(?<=[.!?])\s+|\n', fact.evidence):
        keys = policy_keys(sentence)
        if wanted and keys and not wanted.intersection(keys):
            continue
        text = phrase(sentence)
        if facet == 'approval':
            if wanted and not (wanted & (keys | policy_keys(fact.source_node))):
                source_keys = policy_keys(PurePosixPath(fact.source_doc).stem.replace('_', ' '))
                # Same-policy application approval may use a pronoun rather
                # than repeat the policy title. Approval of probation alone
                # must still not become approval of a loan.
                if not (wanted & source_keys and re.search(r'\b(?:applications?|requests?|purchases?|vouchers?|don|yeu cau)\b', text)):
                    continue
            if re.search(r'\b(?:approves?|approved|approver|approval|signs? off|signed off|phe duyet|nguoi duyet|tham quyen)\b', text):
                return True
        elif facet == 'amount':
            if re.search(r'[£$€₫%]|\b(?:gbp|usd|eur|vnd|net salary|luong rong)\b', sentence, re.I):
                return True
            # Count questions (days, hours, etc.) need a number with its unit.
            count_query = re.search(r'\b(?:how many|bao nhieu|days?|hours?|ngay|gio)\b', phrase(req.query))
            if count_query and re.search(r'\b(?:\d+(?:[.,]\d+)?|one|two|three|four|five)\s+(?:days?|weeks?|months?|years?|hours?|ngay|tuan|thang|nam|gio)\b', text):
                return True
        elif facet == 'duration':
            if re.search(r'\b(?:\d+|one|two|three|four|five)\s+(?:days?|weeks?|months?|years?|hours?|ngay|tuan|thang|nam|gio)\b', text):
                return True
        elif facet == 'condition':
            if re.search(r'\b(?:only|after|before|must|requires?|subject to|eligible|completed|if|provided|chi khi|sau khi|truoc khi|phai|dieu kien)\b', text):
                return True
        elif facet == 'schedule':
            if re.search(r'\b(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|morning|afternoon|week\s*\d+|week\s+six|half way|halfway|midway|thu hai|thu ba|thu tu|thu nam|thu sau|thu bay|chu nhat|buoi sang|buoi chieu)\b', text):
                return True
        elif facet == 'work_pattern':
            query_text = phrase(req.query)
            if re.search(r'\b(?:compressed hours?|reduced hours?|working patterns?|compressed working|don gio|gio lam viec nen)\b', text):
                return True
            if 'don gio' in query_text and 'compressed hours' in text:
                return True
            if 'gio lam viec nen' in query_text and ('reduced hours' in text or 'working patterns' in text):
                return True
        elif facet == 'investment_return':
            # A pension contribution percentage is not an investment return.
            if re.search(r'\b(?:guarantee\w*|guaranteed|bao dam|cam ket)\b', text) and re.search(r'\b(?:investment )?returns?\b|\bloi nhuan\b|\blai suat\b', text):
                return True
        elif facet == 'item_use':
            # A scheme name or a related benefit is not proof that the
            # particular item in the question is eligible.
            query_terms = meaningful_words(req.query)
            query_text = phrase(req.query)
            if (re.search(r'\b(?:nguoi than|gia dinh|relative|family member|someone else)\b', query_text)
                    and re.search(r'\b(?:for yourself|yourself only|personal use)\b', text)):
                return True
            query_terms -= {
                'can', 'use', 'buy', 'purchase', 'used', 'bought', 'support', 'scheme',
                'co', 'the', 'dung', 'mua', 'phep', 'chuong', 'trinh', 'nao', 'khong',
                'cycle', 'work', 'techscheme', 'help', 'to', 'for', 'me', 'i',
                'xe', 'car', 'cars', 'bike', 'bikes', 'bicycle', 'bicycles', 'vehicle', 'vehicles',
                'free', 'provide', 'offers', 'offered', 'scheme', 'does', 'provide',
            }
            evidence_terms = meaningful_words(sentence)
            if query_terms and query_terms.intersection(evidence_terms):
                return True
    return False


def supports_requirement(fact, req):
    return fact_matches_policy(fact, req) and all(
        facet_supported(fact, req, facet) for facet in requested_facets(req))


def answer_candidate(fact, req):
    """A bridge may be useful for traversal without answering a requested facet."""
    facets = requested_facets(req)
    return fact_matches_policy(fact, req) and (
        not facets or any(facet_supported(fact, req, facet) for facet in facets))


def fallback_candidates(facts, requirements):
    """Return only fallback evidence that covers the requested policy/facets."""
    from .citation_registry import stable_fact_key
    selected, seen = [], set()
    buckets = []
    for req in requirements:
        bucket = [f for f in facts if answer_candidate(f, req)]
        if not candidate_coverage(bucket, req, require_all_facets=False):
            bucket = []
        bucket.sort(key=lambda f: (not supports_requirement(f, req), -f.score, stable_fact_key(f)))
        buckets.append(bucket)
    for index in range(max((len(b) for b in buckets), default=0)):
        for bucket in buckets:
            if index < len(bucket):
                f = bucket[index]
                key = stable_fact_key(f)
                if key not in seen:
                    selected.append(f)
                    seen.add(key)
    return selected


def candidate_coverage(facts, req, require_all_facets=True):
    policies = policy_keys(req.query)
    if not require_all_facets and not policies:
        facets = requested_facets(req)
        sensitive = facets & {'approval', 'item_use', 'investment_return'}
        if sensitive and not all(any(facet_supported(f, req, facet) for f in facts) for facet in sensitive):
            return False
        query_words = meaningful_words(req.query)
        evidence_words = set().union(*(meaningful_words(
            ' '.join((f.evidence, f.source_node, f.target_node, f.source_doc))) for f in facts))
        # A city or a generic benefit word alone must not make unrelated
        # chunks look relevant (e.g. a London job ad for a rent subsidy query).
        return len(query_words & evidence_words) >= (2 if len(query_words) > 3 else 1)
    if len(policies) > 1:
        # A single requirement mentioning two policies cannot borrow all its
        # facets from one of them. Planner decomposition remains preferable.
        facets = requested_facets(req)
        if not require_all_facets:
            facets &= {'approval', 'item_use', 'investment_return'}
        if not require_all_facets:
            relevant = [f for f in facts if fact_matches_policy(f, req)]
            sensitive = requested_facets(req) & {'approval', 'item_use', 'investment_return'}
            if sensitive and not all(any(facet_supported(f, req, facet) for f in facts) for facet in sensitive):
                return False
            if relevant:
                return True
            # Embedding can retrieve an equivalent cross-language phrase that
            # the reviewed alias list does not yet contain. Allow a small
            # lexical bridge, while excluding generic benefit words above.
            query_words = meaningful_words(req.query)
            evidence_words = set().union(*(meaningful_words(
                ' '.join((f.evidence, f.source_node, f.target_node, f.source_doc))) for f in facts))
            return len(query_words & evidence_words) >= (2 if len(query_words) > 3 else 1)
        for policy in policies:
            scoped = replace(req, query=policy, purpose=' '.join(facets))
            relevant = [f for f in facts if fact_matches_policy(f, scoped)]
            if not relevant or not all(any(facet_supported(f, scoped, facet) for f in relevant) for facet in facets):
                return False
        return True
    relevant = [f for f in facts if fact_matches_policy(f, req)]
    facets = requested_facets(req)
    if not relevant:
        if not require_all_facets:
            query_words = meaningful_words(req.query)
            evidence_words = set().union(*(meaningful_words(
                ' '.join((f.evidence, f.source_node, f.target_node, f.source_doc))) for f in facts))
            return len(query_words & evidence_words) >= (2 if len(query_words) > 3 else 1)
        return False
    if facets and require_all_facets:
        return all(any(facet_supported(f, req, facet) for f in relevant) for facet in facets)
    if facets:
        # These facets are especially prone to unsafe inference from an
        # adjacent benefit (for example, pension contribution vs investment
        # return, or Cycle to Work vs an unrelated purchase).
        sensitive = facets & {'approval', 'item_use', 'investment_return'}
        if not all(any(facet_supported(f, req, facet) for f in relevant) for facet in sensitive):
            return False
        return True
    if not require_all_facets:
        return True
    # Conservative fallback for requests without an identified facet.
    words = meaningful_words(req.query)
    seen = set().union(*(meaningful_words(f.evidence) for f in relevant))
    if not require_all_facets:
        return bool(words & seen)
    return bool(words) and len(words & seen) / len(words) >= .6
