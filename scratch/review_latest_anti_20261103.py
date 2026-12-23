"""Probe vector reuse for windowed facts without network, models or Neo4j writes."""
import json
from pathlib import Path
import runpy
import sys
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.rag.graph_retrieval import GraphRetrievalCoordinator


def run_case(reverse):
    helper = runpy.run_path(str(ROOT / 'scratch/verify_all_codex_fixes.py'))['run_retrieval']
    e0 = np.zeros(768, dtype=np.float32)
    e1 = np.zeros(768, dtype=np.float32)
    e0[0], e1[1] = 1, 1
    vectors = [e1, e0] if reverse else [e0, e1]
    index = SimpleNamespace(fact_vectors=np.stack(vectors), fact_records=[
        SimpleNamespace(identity='2', row_index=0), SimpleNamespace(identity='2', row_index=1)])
    captured = []
    class CaptureCoordinator(GraphRetrievalCoordinator):
        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            self.backend.encode_queries.return_value = np.array([e0])
        def retrieve(self, *args, **kwargs):
            result = super().retrieve(*args, **kwargs)
            captured.append(result)
            return result
    with patch.dict(helper.__globals__, {'GraphRetrievalCoordinator': CaptureCoordinator, 'object': lambda: index}):
        helper()
    return [f.fact_id for f in captured[0].selected_facts]


if __name__ == '__main__':
    print(json.dumps({'same_fact_two_windows': {
        'relevant_window_first': run_case(False),
        'relevant_window_last': run_case(True),
    }}, indent=2))
