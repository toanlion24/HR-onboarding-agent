"""Read-only, offline reproduction of BFS review findings; no LLM/DB calls."""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from app.rag.graph_traversal import RequestBudget, TraversalLimits, traverse_requirement, check_heuristic_coverage
from app.rag.models import GraphFact
from app.rag.multihop import MultiHopCoordinator
from app.rag.retrieval_plan import Requirement

def fact(source, relation, target, evidence, **extra):
    return GraphFact(source, relation, target, 'benefits/test.md', evidence,
                     evidence=evidence, chunk_id=source + target,
                     source_entity_id=source, target_entity_id=target, **extra)

def edge(f, other, kind='Policy'):
    return {'fact': f, 'other_entity_id': other, 'other_entity_name': other,
            'other_entity_kind': kind, 'direction': 'forward'}

results = {}
req = Requirement('r', 'Who approves Season Ticket Loan?')
irrelevant = fact('Cycle', 'SUBMITS_TO', 'People', 'People team approves Cycle to Work applications.')
accepted, trace = traverse_requirement(req, ['loan'], expand_fn=lambda *a: ([edge(irrelevant, 'People', 'Role')], False),
                                      request_budget=RequestBudget(), limits=TraversalLimits(max_business_depth=1))
results['unrelated_approval_accepted'] = len(accepted) == 1

loan = fact('Loan', 'HAS_CONDITION', 'Probation', 'Season Ticket Loan requires completed probation.')
results['mixed_policy_evidence_stops_as_covered'] = check_heuristic_coverage([loan, irrelevant], req)

passage = fact('Source', 'INCLUDES', 'Bridge', 'An unrelated source passage.', evidence_kind='document_passage')
calls = []
def expand(entity_id, *args):
    calls.append(entity_id)
    return ([edge(passage, 'Bridge', 'Information')], False) if entity_id == 'Source' else ([], False)
traverse_requirement(Requirement('r', 'missing approval authority'), ['Source'], expand_fn=expand,
                     request_budget=RequestBudget(), limits=TraversalLimits(max_business_depth=2))
results['document_passage_used_as_bridge'] = calls == ['Source', 'Bridge']

clock = lambda: 1000.0
coord = MultiHopCoordinator(search_fn=lambda *a, **kw: [], bfs_enabled=True,
    adjacency_fn=lambda *a: ([], False), traversal_limits=TraversalLimits(max_elapsed_ms=1500),
    deadline=1030.0, clock=clock)
results['configured_bfs_1500ms_effective_deadline_ms'] = (coord.budget.deadline - coord.budget.start_time) * 1000

folder = ROOT / 'data/graph_optimization/bfs_20261102_234500'
cases = json.loads((folder / 'cases_frozen.json').read_text(encoding='utf-8'))
runs = json.loads((folder / 'retrieval_candidate.json').read_text(encoding='utf-8'))
results['direct_single_requirement_cases_bypassing_bfs_in_service'] = sum(
    c['frozen_plan']['plan_mode'] == 'direct' or len(c['frozen_plan']['requirements']) <= 1 for c in cases)
results['candidate_cases'] = len(runs)
results['candidate_depth_2_cases'] = sum(r['depth_reached'] >= 2 for r in runs)
results['candidate_cases_consuming_4_adjacency_calls'] = sum(r['adjacency_calls'] == 4 for r in runs)
results['empty_gold_cases_automatically_scored_perfect'] = [c['id'] for c in cases if not c['expected_evidence_groups']]
results['gold_answer_in_query_examples'] = [{k: c[k] for k in ('id', 'question', 'frozen_plan')} for c in cases if c['id'] in ('dir_01', 'dir_03', 'dir_04', 'vi_09')]

from scratch.snapshot_graph_search import SnapshotGraphSearch
snapshot = SnapshotGraphSearch(ROOT / 'data/backups/neo4j_pre_production_20261026_040644.json')
probe_entity = None
before_count = 0
for entity_id in snapshot.entities:
    rows, _ = snapshot.get_entity_adjacency(entity_id, as_of='2026-11-02')
    if rows:
        probe_entity, before_count = entity_id, len(rows)
        break
# Deliberately alter only the in-memory adapter, never the file or database.
for document in snapshot.documents.values():
    document['status'] = 'draft'
after_rows, _ = snapshot.get_entity_adjacency(probe_entity, as_of='2026-11-02')
results['snapshot_adapter_returns_facts_after_all_documents_made_draft_in_memory'] = {
    'before_count': before_count, 'after_count': len(after_rows)}

assert results['unrelated_approval_accepted']
assert results['mixed_policy_evidence_stops_as_covered']
assert results['document_passage_used_as_bridge']
assert results['configured_bfs_1500ms_effective_deadline_ms'] == 30000
assert results['candidate_depth_2_cases'] == 0
assert after_rows
out = Path(__file__).with_name('probe_results.json')
out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')
sys.stdout.reconfigure(encoding='utf-8')
print(json.dumps(results, ensure_ascii=False, indent=2))
