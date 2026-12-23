"""Read-only component comparison using actual questions, without oracle plans.

This is development evidence, not a held-out evaluation or live Cypher test.
No model, production connection, schema writes, or modification of old results.
"""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.rag.multihop import MultiHopCoordinator, update_final_coverage
from app.rag.retrieval_plan import Requirement, RetrievalPlan
from app.rag.evidence_selection import build_multihop_context
from app.rag.citation_registry import stable_fact_key
from scratch.snapshot_graph_search import SnapshotGraphSearch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    snapshot_file = ROOT/'data/backups/neo4j_pre_production_20261026_040644.json'
    cases_file = ROOT/'data/graph_optimization/bfs_20261102_234500/cases_frozen.json'
    snapshot = SnapshotGraphSearch(snapshot_file)
    cases = json.loads(cases_file.read_text(encoding='utf-8'))
    runs = []
    for index, case in enumerate(cases):
        # The literal user's question is the only input; never use frozen_plan
        # (several old plans contain the answer being evaluated).
        plan = RetrievalPlan('direct', [Requirement('question', case['question'])])
        for enabled in ((False, True) if index % 2 == 0 else (True, False)):
            start = time.monotonic()
            result = MultiHopCoordinator(search_fn=snapshot.search,
                state_fn=lambda: {'generation': snapshot.generation, 'revision': snapshot.revision},
                as_of='2026-11-03', bfs_enabled=enabled, adjacency_fn=snapshot.get_entity_adjacency,
                seed_fn=snapshot.get_seed_entities).execute(plan)
            context, _, selected = build_multihop_context(result.facts_by_requirement,
                                                        plan.requirements, result.registry)
            update_final_coverage(result, selected)
            ids = result.registry.valid_citation_ids()
            # Check exact source evidence and metadata against the immutable
            # snapshot, not a constant True or a number in a source filename.
            evidence_valid = all(any(
                f.evidence == raw.get('evidence') and f.chunk_id == raw.get('chunk_id')
                and f.source_doc == raw.get('source_doc') and f.version == raw.get('version')
                for raw in snapshot.facts.values()) for f in selected)
            citation_valid = ids == set(range(1, len(selected)+1)) and all(
                f.citation == '['+str(i)+']' and f.citation in context for i, f in enumerate(selected, 1))
            groups = case['expected_evidence_groups']
            runs.append({'case_id': case['id'], 'category': case['category'], 'bfs_enabled': enabled,
                'input_query': case['question'], 'evidence_groups_matched': sum(g in context for g in groups),
                'evidence_groups_total': len(groups),
                'recall': sum(g in context for g in groups)/len(groups) if groups else None,
                'empty_gold_requires_manual_unknown_review': not bool(groups),
                'citation_registry_valid': citation_valid, 'snapshot_evidence_valid': evidence_valid,
                'elapsed_ms_including_context': round((time.monotonic()-start)*1000, 2),
                'facts': [{'key': stable_fact_key(f), 'source': f.source_doc, 'citation': f.citation,
                           'evidence': f.evidence, 'qualifiers': f.qualifiers} for f in selected],
                'context': context, 'trace': result.trace})
    summary = {'evaluation_kind': 'offline_component_development_raw_questions_no_planner',
        'not_live_neo4j': True, 'not_service_end_to_end': True, 'not_unseen_holdout': True,
        'snapshot_unchanged': snapshot.verify_unchanged(), 'snapshot_sha256': snapshot.sha256,
        'cases_sha256': hashlib.sha256(cases_file.read_bytes()).hexdigest(),
        'runs': len(runs), 'verdict': 'LIVE_INTEGRATION_AND_ANSWER_REVIEW_PENDING'}
    for enabled in (False, True):
        subset = [r for r in runs if r['bfs_enabled'] == enabled]
        positive = [r for r in subset if r['recall'] is not None]
        summary['candidate' if enabled else 'baseline'] = {
            'positive_gold_cases': len(positive), 'perfect_evidence_recall_cases': sum(r['recall']==1 for r in positive),
            'mean_evidence_group_recall': sum(r['recall'] for r in positive)/len(positive),
            'invalid_citation_cases': sum(not r['citation_registry_valid'] for r in subset),
            'invalid_snapshot_evidence_cases': sum(not r['snapshot_evidence_valid'] for r in subset),
            'adjacency_calls': sum(r['trace'].get('adjacency_calls', 0) for r in subset),
            'depth_2_with_selected_path_cases': sum(any(
                p['depth'] >= 2 and p['fact_key'] in {f['key'] for f in r['facts']}
                for trace in r['trace'].get('traversal_trace', {}).values() for p in trace.get('paths', [])) for r in subset)}
    (args.output/'results.json').write_text(json.dumps(runs, ensure_ascii=False, indent=2), encoding='utf-8')
    (args.output/'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
