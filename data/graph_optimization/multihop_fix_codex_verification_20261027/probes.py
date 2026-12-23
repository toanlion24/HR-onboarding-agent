"""Diagnostics with annotation names injected in memory; production source is unchanged.

This bypass is solely to inspect behavior after the current import blocker.
It is not evidence that the application imports or tests pass unmodified.
"""
import builtins
import json
from pathlib import Path
import runpy
import sys
import typing
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / '.graph-test-deps')]
builtins.GraphFact = runpy.run_path(str(ROOT / 'app/rag/models.py'))['GraphFact']
builtins.Optional = typing.Optional

from app.rag.models import GraphFact
from app.rag.multihop import verify_fact_supports_requirement
from app.rag.retrieval_plan import Requirement
from app.rag.evidence_selection import build_multihop_context
from app.rag.citation_registry import CitationRegistry
from scripts.evaluate_multihop_benchmark import check_claims, evaluate_case, check_citation_supports_claim

text = 'Ask your line manager whether probation is complete before applying for a Season Ticket Loan.'
fact = GraphFact('Employee', 'REQUIRES', 'Completed probation', 'loan.md', text,
    evidence=text, chunk_context=text, chunk_id='c1')
results = {'diagnostic_only_import_bypass': True}
results['approval_condition_still_accepted'] = verify_fact_supports_requirement(
    fact, Requirement('approval', 'Who approves Season Ticket Loan?'))
results['amount_question_satisfied_by_condition'] = verify_fact_supports_requirement(
    fact, Requirement('amount', 'Season Ticket Loan maximum amount'))

evidence = 'Employees may use the equipment allowance.'
context = 'Only after completing DSE training. ' + evidence + ' Unrelated background. ' * 150
f = GraphFact('Employee', 'ELIGIBLE_FOR', 'Equipment allowance', 'equipment.md', evidence,
    evidence=evidence, chunk_context=context, chunk_id='c2')
packed, trace, final = build_multihop_context({'equipment': [f]},
    [Requirement('equipment', 'equipment allowance')], CitationRegistry(), max_chars=1000)
results['compact_condition_loss'] = {'packed_chars': len(packed),
    'evidence_admitted': bool(final), 'condition_in_prompt': 'DSE' in packed,
    'condition_in_final_fact_context': bool(final and 'DSE' in final[0].chunk_context)}

results['grader_missing_condition'] = check_claims(
    'All permanent employees are eligible to receive the annual equipment allowance.',
    ['All permanent employees are eligible to receive the annual equipment allowance after probation.'], [])
kb = Mock()
source = {'citation': '[1]', 'evidence': 'Employees have 38 days of annual leave.'}
answer = 'Lock the laptop screen when leaving your desk [1].'
kb.answer.return_value = {'answer': answer, 'sources': [source], 'retrieval': {}}
graded = evaluate_case(kb, {'id': 'probe', 'question': 'Laptop security?', 'expected_behavior': 'answer'})
results['citation_support_not_wired'] = {'grader_valid_citations': graded['valid_citations'],
    'standalone_support_helper': check_citation_supports_claim(answer, [source]),
    'support_helper_result_in_evaluate_case': 'citation_support' in graded}

kb.answer.return_value = {'answer': 'Annual leave is available [1].',
    'sources': [{'source': 'holiday.md', 'citation': 'section Annual leave',
        'evidence': 'Annual leave is available.'}], 'retrieval': {}}
results['legacy_citation_rejected'] = not evaluate_case(kb, {
    'id': 'legacy', 'question': 'Annual leave?', 'expected_behavior': 'answer'})['valid_citations']

Path(__file__).with_name('probe_results.json').write_text(
    json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps(results, ensure_ascii=True, indent=2))
