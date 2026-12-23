"""Offline recheck of the claimed BFS fixes. No model/DB calls or snapshot writes."""
import json
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from app.rag.graph_traversal import RequestBudget, TraversalLimits, traverse_requirement, check_heuristic_coverage, is_relevant_candidate_fact
from app.rag.models import GraphFact
from app.rag.multihop import MultiHopCoordinator
from app.rag.retrieval_plan import Requirement
from scratch.snapshot_graph_search import SnapshotGraphSearch

def f(s, r, t, evidence, **extra):
    return GraphFact(s, r, t, 'test.md', evidence, evidence=evidence,
                     source_entity_id=s, target_entity_id=t, chunk_id=s+t, **extra)
def edge(fact, other, kind='Policy'):
    return {'fact': fact, 'other_entity_id': other, 'other_entity_name': other,
            'other_entity_kind': kind, 'direction': 'forward'}

req = Requirement('r', 'Who approves Season Ticket Loan?')
loan = f('Loan', 'REQUIRES', 'Probation', 'Season Ticket Loan requires completed probation.')
cycle = f('Cycle', 'SUBMITS_TO', 'People', 'People team approves Cycle to Work applications.')
results = {
    'wrong_policy_approval_still_relevant': is_relevant_candidate_fact(cycle, req),
    'mixed_policy_coverage_still_true': check_heuristic_coverage([loan, cycle], req),
    'unrelated_short_evidence_accepted': is_relevant_candidate_fact(f('X','INCLUDES','Y','Free coffee.'), req),
}
calls = []
passage = f('Source', 'INCLUDES', 'Bridge', 'An unrelated source passage.', evidence_kind='document_passage')
def expand(eid, *args):
    calls.append(eid)
    return ([edge(passage, 'Bridge', 'Information')], False) if eid == 'Source' else ([], False)
traverse_requirement(Requirement('r', 'missing approval authority'), ['Source'],
    expand_fn=expand, request_budget=RequestBudget())
results['passage_bridge_queries'] = calls
coord = MultiHopCoordinator(search_fn=lambda *a, **kw: [], bfs_enabled=True,
    adjacency_fn=lambda *a: ([], False), traversal_limits=TraversalLimits(max_elapsed_ms=1500),
    deadline=1030, clock=lambda: 1000)
results['effective_bfs_deadline_ms'] = (coord.budget.deadline-coord.budget.start_time)*1000

snap = SnapshotGraphSearch(ROOT/'data/backups/neo4j_pre_production_20261026_040644.json')
for eid in snap.entities:
    rows, _ = snap.get_entity_adjacency(eid, as_of='2026-11-02')
    if rows:
        break
for doc in snap.documents.values():
    doc['status'] = 'draft'  # RAM only
rows, _ = snap.get_entity_adjacency(eid, as_of='2026-11-02')
results['snapshot_returns_facts_with_all_docs_draft_in_ram'] = bool(rows)

folder=ROOT/'data/graph_optimization/bfs_20261102_234500'
cases=json.loads((folder/'cases_frozen.json').read_text(encoding='utf-8'))
runs=json.loads((folder/'retrieval_candidate.json').read_text(encoding='utf-8'))
traces=[json.loads(line) for line in (folder/'traversal_trace.jsonl').read_text(encoding='utf-8').splitlines() if line.strip()]
results['reported_depth2_cases']=[{'id':r['case_id'],'category':r['category']} for r in runs if r['depth_reached']>=2]
results['depth2_path_counts']={t['case_id']:sum(p['depth']>=2 for trace in t['traversal_trace'].values() for p in trace.get('paths',[])) for t in traces if t['depth_reached']>=2}
results['chain_cases_with_depth2']=sum(r['depth_reached']>=2 and r['category']=='two_step_chain' for r in runs)
results['service_bypass_case_count']=sum(c['frozen_plan']['plan_mode']=='direct' or len(c['frozen_plan']['requirements'])<=1 for c in cases)
results['total_adjacency_calls']=sum(r['adjacency_calls'] for r in runs)
results['empty_gold_perfect_cases']=[r['case_id'] for r in runs if r['evidence_groups_total']==0 and r['recall']==1]
results['answer_leak_still_present']=next(c['frozen_plan'] for c in cases if c['id']=='dir_04')
Path(__file__).with_name('probe_results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
sys.stdout.reconfigure(encoding='utf-8')
print(json.dumps(results,ensure_ascii=False,indent=2))
