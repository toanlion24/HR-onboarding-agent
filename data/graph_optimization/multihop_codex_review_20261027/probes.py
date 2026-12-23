"""Read-only, mocked reproductions for the multi-hop review. No external calls."""
import json
import sys
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / '.graph-test-deps'))

from app.rag.models import GraphFact
from app.rag.retrieval_plan import Requirement, RetrievalPlan, parse_plan
from app.rag.multihop import MultiHopCoordinator
from app.rag.citation_registry import CitationRegistry
from app.rag.evidence_selection import build_multihop_context
from app.rag.service import HRKnowledgeBase
from app.config import settings
from scripts.evaluate_multihop_benchmark import check_claims, evaluate_case


def fact(doc='loan.md', chunk='c1', text='Season Ticket Loan requires completed probation.', context=None):
    return GraphFact(source_node='Employee', relation='REQUIRES',
        target_node='Completed probation', source_doc=doc, fact=text,
        document_id=doc, chunk_id=chunk, evidence=text,
        chunk_context=context if context is not None else text)


results = {}
reqs = [Requirement('loan', 'Season Ticket Loan conditions'),
        Requirement('approval', 'Season Ticket Loan approval')]
coordinator = MultiHopCoordinator(search_fn=lambda *a, **kw: [fact()])
res = coordinator.execute(RetrievalPlan('decomposed', reqs))
results['unanswered_approval_marked_found'] = res.trace

first = fact(context='Season Ticket Loan ' + 'equipment ' * 180)
second = fact('probation.md', 'c2', 'Probation duration is three months.')
context, trace, final = build_multihop_context(
    {'loan': [first], 'probation': [second]},
    [reqs[0], Requirement('probation', 'probation duration')],
    CitationRegistry(), max_chars=1000)
results['context_budget_and_starvation'] = {
    'configured_max_chars': 1000, 'actual_chars': len(context),
    'final_sources': [f.source_doc for f in final], 'trace': trace}

raw = json.dumps({'requirements': [
    {'id': 'R1', 'query': 'Season Ticket Loan conditions'},
    {'id': 'r2', 'query': 'approval authority', 'depends_on': ['r1']}]})
parsed = parse_plan(raw, 'Season Ticket Loan conditions and approval authority')
seen = []
def search(query, *a, **kw):
    seen.append(query)
    return [fact()]
MultiHopCoordinator(search_fn=search).execute(parsed)
results['case_mismatched_dependency'] = {
    'accepted_plan': parsed.to_dict(), 'executed_queries': seen}

kb = HRKnowledgeBase.__new__(HRKnowledgeBase)
kb.search_graph = Mock(return_value=[])
retry_plan = RetrievalPlan('decomposed', [
    Requirement('loan', 'Season Ticket Loan conditions'),
    Requirement('cycle', 'Cycle to Work amount'),
    Requirement('pension', 'pension contribution')])
kb._plan_retrieval = Mock(return_value=(retry_plan, {'planner_calls': 0}))
with patch('app.rag.service.navigation_intent', return_value=None), \
     patch('app.rag.service.social_intent', return_value=False), \
     patch('app.rag.service.query_guidance', return_value=None), \
     patch('app.rag.service.needs_resolution', return_value=False), \
     patch('app.rag.service.Neo4jStore.state', side_effect=[
         {'generation': 'g1', 'revision': 1}, {'generation': 'g2', 'revision': 2},
         {'generation': 'g2', 'revision': 2}, {'generation': 'g2', 'revision': 2}]), \
     patch.object(settings, 'multihop_max_search_calls', 4), \
     patch.object(settings, 'multihop_max_expansion_rounds', 1):
    response = kb._answer_multihop('Season Ticket Loan and Cycle to Work and pension')
results['retry_budget_reset'] = {
    'configured_max_search_calls': 4,
    'actual_search_calls': kb.search_graph.call_count,
    'reported_search_calls': response['retrieval']['multihop_trace']['search_calls']}

state_error_kb = HRKnowledgeBase.__new__(HRKnowledgeBase)
state_error_kb.search_graph = Mock(return_value=[])
state_error_kb._plan_retrieval = Mock(return_value=(
    RetrievalPlan('direct', [Requirement('loan', 'Season Ticket Loan')]), {}))
with patch('app.rag.service.navigation_intent', return_value=None), \
     patch('app.rag.service.social_intent', return_value=False), \
     patch('app.rag.service.query_guidance', return_value=None), \
     patch('app.rag.service.needs_resolution', return_value=False), \
     patch('app.rag.service.Neo4jStore.state', side_effect=RuntimeError('state unavailable')):
    state_response = state_error_kb._answer_multihop('Season Ticket Loan')
results['snapshot_read_error_swallowed'] = {
    'returned_strategy': state_response['retrieval']['strategy'],
    'generation': state_response['retrieval']['multihop_trace']['generation'],
    'search_calls': state_error_kb.search_graph.call_count}

direct_modes = {}
for enabled in (False, True):
    direct_kb = HRKnowledgeBase.__new__(HRKnowledgeBase)
    direct_kb.client = Mock()
    direct_kb.search_graph = Mock(return_value=[fact()])
    fake_response = Mock()
    fake_response.choices = [Mock(message=Mock(content='Only after probation [1].'))]
    with patch.object(settings, 'multihop_enabled', enabled), \
         patch('app.rag.service.navigation_intent', return_value=None), \
         patch('app.rag.service.social_intent', return_value=False), \
         patch('app.rag.service.query_guidance', return_value=None), \
         patch('app.rag.service.needs_resolution', return_value=False), \
         patch('app.rag.service.Neo4jStore.state', return_value={'generation': 'fixed', 'revision': 1}), \
         patch('app.rag.service.adjacent_facts', return_value=([fact()], {})) as adjacent, \
         patch('app.rag.service.complete', return_value=(fake_response, {})):
        direct_kb.answer('Season Ticket Loan conditions')
    direct_modes[str(enabled)] = {
        'search_args': str(direct_kb.search_graph.call_args_list),
        'adjacent_facts_calls': adjacent.call_count}
results['direct_path_regression'] = direct_modes

# The benchmark checker ignores claim suffixes and negation.
results['claim_checker_false_positive'] = check_claims(
    'The company does not provide 25 days of annual leave.',
    ['25 days of annual leave excluding bank holidays'], [])
mock_kb = Mock()
mock_kb.answer.return_value = {
    'answer': 'All staff qualify [999].', 'sources': [], 'retrieval': {}}
results['citation_checker_false_positive'] = evaluate_case(mock_kb, {
    'id': 'probe', 'question': 'Who qualifies?', 'expected_behavior': 'answer'})

directory = ROOT / 'data/graph_optimization/multihop_20261027'
cases = json.loads((directory / 'benchmark_cases.json').read_text(encoding='utf-8'))
missing = [{'id': c['id'], 'source': source} for c in cases
    for source in c.get('reference_docs', [])
    if not (ROOT / 'data/documents' / source).is_file()]
results['benchmark_reference_audit'] = {
    'cases': len(cases), 'references': sum(len(c.get('reference_docs', [])) for c in cases),
    'missing_references': missing,
    'cases_with_missing_references': len({r['id'] for r in missing})}

runs = {}
for name in ('baseline', 'candidate'):
    data = json.loads((directory / f'benchmark_{name}.json').read_text(encoding='utf-8'))
    rows = data['results']
    successful = [r for r in rows if r['status'] == 'success']
    runs[name] = {r['id']: r for r in successful}
    results[f'{name}_saved_run'] = {
        'attempted': len(rows), 'successful': len(successful),
        'errors': len(rows) - len(successful),
        'last_id': rows[-1]['id'] if rows else None,
        'categories': sorted({r['category'] for r in rows}),
        'coverage_unvalidated': sum(r['claim_eval']['claim_coverage_rate'] for r in successful) / max(1, len(successful))}
common = sorted(runs['baseline'].keys() & runs['candidate'].keys())
results['paired_saved_cases'] = {
    'ids': common,
    'count': len(common),
    'metrics_are_unvalidated': True,
    **{name: {
        'average_seconds': sum(runs[name][i]['elapsed_seconds'] for i in common) / max(1, len(common)),
        'coverage': sum(runs[name][i]['claim_eval']['claim_coverage_rate'] for i in common) / max(1, len(common))}
       for name in runs}}

output = Path(__file__).with_name('probe_results.json')
output.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding='utf-8')
print(json.dumps({
    'context_budget': results['context_budget_and_starvation'],
    'coverage_status': res.trace['requirement_status'],
    'claim_false_positive': results['claim_checker_false_positive'],
    'citation_false_positive': results['citation_checker_false_positive']['valid_citations'],
    'missing_reference_cases': results['benchmark_reference_audit']['cases_with_missing_references'],
    'baseline': results['baseline_saved_run'], 'candidate': results['candidate_saved_run'],
    'paired': results['paired_saved_cases'],
    'retry_budget': results['retry_budget_reset'],
    'state_read_error': results['snapshot_read_error_swallowed'],
    'direct_path': results['direct_path_regression'],
}, indent=2, ensure_ascii=True))
