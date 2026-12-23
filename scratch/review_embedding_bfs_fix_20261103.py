"""Read-only focused follow-up probes; no providers, Docker or live graph writes."""
import json
import runpy
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import app.rag.graph_retrieval as gr
import app.rag.service as service
from app.config import settings
from app.rag.retrieval_plan import Requirement, RetrievalPlan
from app.rag.models import GraphFact


def main():
    old = runpy.run_path(str(ROOT / 'scratch/verify_all_codex_fixes.py'))
    out = {
        'duplicate_bridge_retest': old['run_retrieval'](),
        'final_state_failure_retest': old['run_retrieval'](True),
        'blacklist_removed': not hasattr(gr, 'is_unsupported_query'),
    }
    coord = gr.GraphRetrievalCoordinator(backend=MagicMock())
    facts = [GraphFact(source_node='Policy', relation='REQUIRES', target_node='Procedure',
                       source_doc=f'{i}.md', fact='Policy requires Procedure', evidence='Evidence',
                       chunk_id=str(i), fact_id=str(i), chunk_context='Context') for i in (1, 2)]
    ctx, cmap, src = coord._build_context_and_citations(facts, max_chars=1)
    out['context_tiny_budget_retest'] = {'chars': len(ctx), 'citations': len(cmap), 'sources': len(src)}

    # Deterministic virtual clock: encoder scoring consumes two seconds after
    # all graph state checks, despite an explicit ten-millisecond request budget.
    now = [100.0]
    captured = []
    class CaptureCoordinator(gr.GraphRetrievalCoordinator):
        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            def slow_passages(texts):
                import numpy as np
                now[0] += 2.0
                return np.ones((len(texts), 768), dtype=np.float32)
            self.backend.encode_passages.side_effect = slow_passages
        def retrieve(self, *args, **kwargs):
            kwargs['timeout'] = .01
            result = super().retrieve(*args, **kwargs)
            captured.append(result)
            return result
    probe = old['run_retrieval']
    with patch.dict(probe.__globals__, {'GraphRetrievalCoordinator': CaptureCoordinator}), \
         patch('app.rag.graph_retrieval.time.monotonic', side_effect=lambda: now[0]):
        probe()
    out['ranking_outside_deadline'] = {
        'budget_ms': 10, 'returned_elapsed_ms': captured[0].trace['elapsed_ms'],
        'stop_reason': captured[0].trace['stop_reason'], 'returned_facts': len(captured[0].selected_facts),
    }

    kb = service.HRKnowledgeBase.__new__(service.HRKnowledgeBase)
    plan = RetrievalPlan('decomposed', [Requirement('r1', 'pension'), Requirement('r2', 'holiday')])
    kb._plan_retrieval = MagicMock(return_value=(plan, {}))
    kb._unified_graph_answer = MagicMock()
    with patch.object(settings, 'multihop_enabled', True), \
         patch('app.rag.service.social_intent', return_value=False), \
         patch('app.rag.service.navigation_intent', return_value=None), \
         patch('app.rag.service.query_guidance', return_value=None), \
         patch('app.rag.service.needs_resolution', return_value=False), \
         patch('app.rag.service.is_compound_question', return_value=True), \
         patch('app.rag.service.Neo4jStore.state', return_value={'ready': True, 'generation': 'g', 'revision': 1}), \
         patch('app.rag.service.MultiHopCoordinator', side_effect=RuntimeError('OLD_COORDINATOR_REACHED')) as legacy:
        try:
            kb.answer('Explain pension and holiday policies', [])
        except RuntimeError as exc:
            assert str(exc) == 'OLD_COORDINATOR_REACHED'
        out['multihop_flag_route'] = {'old_coordinator_called': legacy.called, 'unified_answer_called': kb._unified_graph_answer.called}
    print(json.dumps(out, indent=2))


if __name__ == '__main__':
    main()
