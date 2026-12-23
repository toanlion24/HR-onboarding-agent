"""Verify all 5 Codex probe checks post-fix."""
import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.rag.graph_retrieval import (
    GraphRetrievalCoordinator,
    RetrievalConfig,
    BATCH_ENTITY_ADJACENCY,
)
from app.rag.semantic_linking import HYDRATE_ENTITIES, SemanticCandidate
from app.rag.neo4j_store import Neo4jStore, GraphUnavailable
from app.rag.models import GraphFact
import numpy as np


def run_retrieval(fail_final_state=False):
    backend = MagicMock()
    # Mock embeddings
    backend.encode_queries.return_value = np.ones((1, 768), dtype=np.float32)
    backend.encode_passages.return_value = np.ones((1, 768), dtype=np.float32)

    coord = GraphRetrievalCoordinator(backend=backend, config=RetrievalConfig(max_seed_entities=1, max_business_depth=2))
    candidate = SemanticCandidate('entity', 'A', .9, coord.scope, 'g', 'h', {})
    wrapper_AB = {
        'row': dict(id=1, fact_id='AB', source_node='Benefit A', target_node='Procedure B',
                    relation='REQUIRES', source_doc='a.md', evidence='Benefit A requires Procedure B.',
                    chunk_id='c1', version='1', source_entity_id='A', target_entity_id='B', status='approved'),
        'source_entity_id': 'A', 'target_entity_id': 'B',
        's_id': 'A', 't_id': 'B', 's_name': 'Benefit A', 't_name': 'Procedure B',
        's_kind': 'Benefit', 't_kind': 'Procedure', 'seed_entity_id': 'A',
        'chunk_context': 'Benefit A requires Procedure B.',
    }
    wrapper_BC = {
        'row': dict(id=2, fact_id='BC', source_node='Procedure B', target_node='Outcome C',
                    relation='LEADS_TO', source_doc='a.md', evidence='Procedure B leads to Outcome C.',
                    chunk_id='c2', version='1', source_entity_id='B', target_entity_id='C', status='approved'),
        'source_entity_id': 'B', 'target_entity_id': 'C',
        's_id': 'B', 't_id': 'C', 's_name': 'Procedure B', 't_name': 'Outcome C',
        's_kind': 'Procedure', 't_kind': 'Outcome', 'seed_entity_id': 'B',
        'chunk_context': 'Procedure B leads to Outcome C.',
    }

    tx = MagicMock()
    def query(cypher, **kwargs):
        res = MagicMock()
        if cypher == HYDRATE_ENTITIES:
            res.data.return_value = [wrapper_AB]
        elif cypher == BATCH_ENTITY_ADJACENCY:
            eids = kwargs.get('entity_ids', [])
            if 'A' in eids:
                res.data.return_value = [wrapper_AB]
            elif 'B' in eids:
                res.data.return_value = [wrapper_BC]
            else:
                res.data.return_value = []
        else:
            res.data.return_value = []
        return res

    tx.run.side_effect = query
    state = {'ready': True, 'generation': 'g', 'revision': 1}
    final = GraphUnavailable('State verification failed') if fail_final_state else state

    try:
        with patch.object(Neo4jStore, 'state', side_effect=[state, final]), \
             patch.object(Neo4jStore, 'read', side_effect=lambda fn, **kw: fn(tx)), \
             patch('app.rag.graph_retrieval.IndexRegistry.load_current', return_value=object()), \
             patch('app.rag.graph_retrieval.get_semantic_candidates', return_value=([candidate], {})), \
             patch('app.rag.graph_retrieval.get_ambiguous_document_sources', return_value=[]):
            result = coord.retrieve('How is Benefit A processed?')
        return dict(
            returned_facts=len(result.selected_facts),
            stop_reason=result.trace['stop_reason'],
            depth=result.trace['depth_reached'],
            batch_calls=[c.kwargs['entity_ids'] for c in tx.run.call_args_list if c.args[0] == BATCH_ENTITY_ADJACENCY],
            passage_encodes=backend.encode_passages.call_count,
            failed_closed=False,
        )
    except GraphUnavailable:
        return dict(failed_closed=True)


def main():
    import app.rag.graph_retrieval as gr
    has_vocab = hasattr(gr, 'UNSUPPORTED_OUT_OF_DOMAIN_VOCAB')
    has_filter = hasattr(gr, 'is_unsupported_query')
    valid_plus_unsupported_question_blocked = has_filter and gr.is_unsupported_query('Explain the pension scheme and pet insurance.')

    coord = GraphRetrievalCoordinator(backend=MagicMock())
    facts = [GraphFact(source_node='Policy', relation='REQUIRES', target_node='Procedure',
                       source_doc=f'{i}.md', fact='Policy requires Procedure', evidence='Evidence ' + str(i),
                       chunk_id=str(i), fact_id=str(i), chunk_context='Context ' + str(i),
                       version='1.0', status='approved') for i in (1, 2)]
    context, citations, sources = coord._build_context_and_citations(facts, max_chars=1)
    context_budget = {
        'context_chars': len(context),
        'configured_max': 1,
        'citation_count': len(citations),
        'source_count': len(sources),
        'second_citation_in_context': '[2]' in context,
    }

    duplicate_first_layer = run_retrieval(fail_final_state=False)
    post_state_failure = run_retrieval(fail_final_state=True)

    # Check evidence coverage
    from scripts.run_benchmark_bc import check_evidence_coverage
    f = MagicMock(evidence='Annual leave is booked in HiBob.', chunk_context='')
    carryover_score = check_evidence_coverage([f], ['carry over'])[0]

    out = {
        'valid_plus_unsupported_question_blocked': valid_plus_unsupported_question_blocked,
        'has_vocab_blacklist': has_vocab,
        'context_budget': context_budget,
        'duplicate_first_layer_stops_bfs': duplicate_first_layer,
        'post_state_failure_returns_evidence': post_state_failure,
        'carryover_credit_for_hibob_only': carryover_score,
    }

    out_path = ROOT / "data" / "artifacts_embedding_bfs_fix_20261103" / "codex_probes_postfix.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)

    print(json.dumps(out, indent=2))


if __name__ == '__main__':
    main()
