"""Select a RAG cosine threshold using only the development fixture, without LLM calls."""
import argparse
import json
from pathlib import Path
from types import SimpleNamespace

from app.config import settings
from app.rag.embeddings import get_embedding_backend
from app.rag.vector_index import VectorIndex, sha256
from app.rag.vector_retrieval import pack_context
from scripts.compare_rag_graphrag import evidence_metrics, write_json
from scripts.evaluation_common import validate_gold


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixture', type=Path, default=Path('tests/fixtures/graph_retrieval_gold.json'))
    parser.add_argument('--top-k', type=int, default=settings.rag_top_k)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Use a new output directory')
    cases = json.loads(args.fixture.read_text(encoding='utf-8'))
    validate_gold(cases, settings.documents_dir)
    backend = get_embedding_backend()
    index = VectorIndex.load(backend)
    vectors = backend.encode_queries([c['question'] for c in cases])
    args.output.mkdir(parents=True)
    rows = []
    for threshold in [0.] + [n/100 for n in range(60, 91)]:
        records = []
        for case, vector in zip(cases, vectors):
            cached = SimpleNamespace(encode_queries=lambda texts, v=vector: v[None, :])
            hits = index.search(case['question'], cached, args.top_k, threshold)
            _, sources = pack_context(hits, settings.rag_context_max_chars)
            records.append(dict(id=case['id'], kind=case['kind'], metrics=evidence_metrics(case, sources)))
        supported = [r for r in records if r['kind'] == 'supported']
        unsupported = [r for r in records if r['kind'] != 'supported']
        rows.append(dict(threshold=threshold,
            exact_evidence_recall=sum(r['metrics']['exact_evidence_hit'] for r in supported)/len(supported),
            unsupported_context_rate=sum(r['metrics']['has_context_for_unsupported'] for r in unsupported)/len(unsupported)
                if unsupported else 0., records=records))
    # Maximize gold evidence recall first. On ties minimize unsupported contexts,
    # then choose the highest threshold. This is retrieval tuning, not answer judging.
    best = max(rows, key=lambda r: (r['exact_evidence_recall'], -r['unsupported_context_rate'], r['threshold']))
    write_json(args.output / 'calibration.json', dict(fixture=str(args.fixture),
        fixture_sha256=sha256(args.fixture.read_bytes()), cases=cases,
        index_build=index.manifest['build_id'], corpus_sha256=index.manifest['corpus']['sha256'],
        model=index.manifest['model'], revision=index.manifest['revision'], top_k=args.top_k,
        context_max_chars=settings.rag_context_max_chars,
        criterion='maximize development exact evidence recall; tie: fewer unsupported contexts; tie: higher threshold',
        selected_threshold=best['threshold'], grid=rows))
    print(json.dumps({k: v for k, v in best.items() if k != 'records'}, indent=2))


if __name__ == '__main__':
    main()
