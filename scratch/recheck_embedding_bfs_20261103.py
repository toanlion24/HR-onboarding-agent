"""Independent mocked probes; never writes Neo4j or calls providers."""
import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.rag.graph_retrieval import GraphRetrievalCoordinator, RetrievalConfig, BATCH_ENTITY_ADJACENCY, is_unsupported_query
from app.rag.semantic_linking import HYDRATE_ENTITIES, SemanticCandidate
from app.rag.neo4j_store import Neo4jStore, GraphUnavailable
from app.rag.models import GraphFact


def run_retrieval(fail_final_state=False):
    backend = MagicMock()
    coord = GraphRetrievalCoordinator(backend=backend, config=RetrievalConfig(max_seed_entities=1))
    candidate = SemanticCandidate('entity', 'A', .9, coord.scope, 'g', 'h', {})
    wrapper = {
        'row': dict(id=1, fact_id='AB', source_node='Benefit A', target_node='Procedure B',
                    relation='REQUIRES', source_doc='a.md', evidence='Benefit A requires Procedure B.',
                    chunk_id='c1', version='1', source_entity_id='A', target_entity_id='B'),
        'source_entity_id': 'A', 'target_entity_id': 'B',
        's_id': 'A', 't_id': 'B', 's_name': 'Benefit A', 't_name': 'Procedure B',
        's_kind': 'Benefit', 't_kind': 'Procedure', 'seed_entity_id': 'A',
        'chunk_context': 'Benefit A requires Procedure B.',
    }
    tx = MagicMock()
    def query(cypher, **kwargs):
        res = MagicMock()
        res.data.return_value = [wrapper] if cypher in (HYDRATE_ENTITIES, BATCH_ENTITY_ADJACENCY) else []
        return res
    tx.run.side_effect = query
    state = {'ready': True, 'generation': 'g', 'revision': 1}
    final = GraphUnavailable('State verification failed') if fail_final_state else state
    with patch.object(Neo4jStore, 'state', side_effect=[state, final]), \
         patch.object(Neo4jStore, 'read', side_effect=lambda fn, **kw: fn(tx)), \
         patch('app.rag.graph_retrieval.IndexRegistry.load_current', return_value=object()), \
         patch('app.rag.graph_retrieval.get_semantic_candidates', return_value=([candidate], {})):
        result = coord.retrieve('How is Benefit A processed?')
    return dict(returned_facts=len(result.selected_facts), stop_reason=result.trace['stop_reason'],
                depth=result.trace['depth_reached'], batch_calls=[c.kwargs['entity_ids'] for c in tx.run.call_args_list if c.args[0] == BATCH_ENTITY_ADJACENCY],
                passage_encodes=backend.encode_passages.call_count)


def main():
    out = {'valid_plus_unsupported_question_blocked': is_unsupported_query('Explain the pension scheme and pet insurance.')}
    coord = GraphRetrievalCoordinator(backend=MagicMock())
    facts = [GraphFact(source_node='Policy', relation='REQUIRES', target_node='Procedure',
                       source_doc=f'{i}.md', fact='Policy requires Procedure', evidence='Evidence ' + str(i),
                       chunk_id=str(i), fact_id=str(i), chunk_context='Context ' + str(i)) for i in (1, 2)]
    context, citations, sources = coord._build_context_and_citations(facts, max_chars=1)
    out['context_budget'] = {'context_chars': len(context), 'configured_max': 1,
                            'citation_count': len(citations), 'source_count': len(sources),
                            'second_citation_in_context': '[2]' in context}
    out['duplicate_first_layer_stops_bfs'] = run_retrieval()
    out['post_state_failure_returns_evidence'] = run_retrieval(fail_final_state=True)
    # Same metric implementation in benchmark, without importing script side effects.
    import ast
    script = Path('scripts/run_benchmark_bc.py').read_text(encoding='utf-8')
    nodes = ast.parse(script).body
    keep = [n for n in nodes if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'EVIDENCE_SYNONYMS' for t in n.targets)]
    keep += [n for n in nodes if isinstance(n, ast.FunctionDef) and n.name == 'check_evidence_coverage']
    env = {}
    exec(compile(ast.Module(body=keep, type_ignores=[]), '<benchmark metric>', 'exec'), env)
    f = MagicMock(evidence='Annual leave is booked in HiBob.', chunk_context='')
    out['carryover_credit_for_hibob_only'] = env['check_evidence_coverage']([f], ['carry over'])[0]
    print(json.dumps(out, indent=2))


if __name__ == '__main__':
    main()
