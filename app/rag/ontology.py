"""Conservative domain/range checks, not a claim-entailment or legal judge.

Evidence can be verbatim while the predicate is false. These guards reject
known category mistakes; semantic review is still needed for valid type pairs.
"""
import re

ACTORS = {"Role", "Department", "Organization"}
CONTRACTS = {
    "HAS_AMOUNT": (None, {"Value"}),
    "HAS_DURATION": (None, {"Value"}),
    "HAS_RATE": (None, {"Value"}),
    "HAS_LIMIT": (None, {"Value"}),
    "HAS_GRADE": ({"Role"}, {"Grade"}),
    "HAS_SKILL": ({"Role"}, {"Skill"}),
    "HAS_RESPONSIBILITY": ({"Role", "Department", "Organization"}, {"Activity", "Procedure", "Policy"}),
    "MEASURED_BY": ({"Role", "Skill", "Activity", "Procedure"}, {"Metric"}),
    "MANAGED_BY": (None, ACTORS | {"System"}),
    "ELIGIBLE_FOR": ({"Role"}, {"Benefit", "Policy", "Procedure"}),
    "HAS_STEP": ({"Procedure", "Policy", "Rule", "Benefit"}, {"Activity", "Procedure", "Rule"}),
    "NEXT_STEP": ({"Activity", "Procedure"}, {"Activity", "Procedure"}),
    "LOCATED_AT": (ACTORS | {"Equipment", "System", "Value", "Information", "Policy", "Procedure", "Benefit"}, {"Location", "Value", "System"} | ACTORS),
    "INSTALLED_ON": ({"System"}, {"Equipment", "System"}),
    "HOSTED_ON": ({"System", "Organization", "Department"}, {"System"} | ACTORS),
    "ROLE_AT": ({"Role", "Department"}, {"Organization", "Department", "Location"}),
    "COMPLIES_WITH": (None, {"Policy", "Rule"}),
    "HAS_CONDITION": ({"Rule", "Policy", "Benefit", "Procedure", "Value"}, {"Rule", "Value", "Policy", "Procedure"}),
    "PROHIBITS": ({"Rule", "Policy", "Procedure"}, {"Activity"}),
}


def semantic_errors(source, predicate, target, evidence):
    errors = []
    a, b = source.get('label', source.get('kind')), target.get('label', target.get('kind'))
    if (a == b and source['name'].casefold().strip() == target['name'].casefold().strip()):
        errors.append('self_loop')
    domain, range_ = CONTRACTS.get(predicate, (None, None))
    if domain is not None and a not in domain:
        errors.append('invalid_domain:' + predicate)
    if range_ is not None and b not in range_:
        errors.append('invalid_range:' + predicate)
    grade_target = re.search(r'\b(?:sfia|grade)\b|cấp (?:bậc|độ)', target['name'], re.I)
    grade_only_quote = re.fullmatch(r'\s*[-*]?\s*(?:grade|cấp bậc)\s*:\s*\d+\s*', evidence, re.I)
    if predicate == 'HAS_AMOUNT' and (grade_target or grade_only_quote):
        errors.append('grade_is_not_amount')
    explicit_order = re.search(r'\b(?:then|next|after|before)\b|sau đó|tiếp theo|trước khi|sau khi', evidence, re.I)
    numbered_steps = len(re.findall(r'^\s*\d+\.\s+', evidence, re.M)) >= 2
    if predicate == 'NEXT_STEP' and not (explicit_order or numbered_steps):
        errors.append('sequence_not_explicit')
    if predicate == 'ELIGIBLE_FOR' and re.search(r'khuyến khích|đặt mục tiêu|điểm cộng|không chắc chắn', evidence, re.I):
        errors.append('recommendation_is_not_eligibility')
    return errors
