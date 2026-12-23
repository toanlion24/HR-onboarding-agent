"""Read-only, quote-bound paired retrieval evaluation; zero LLM calls."""
import argparse
from dataclasses import asdict
from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import numpy as np
from app.config import settings
from app.rag.embeddings import get_embedding_backend
from app.rag.graph_retrieval import GraphRetrievalCoordinator, RetrievalConfig
from app.rag.neo4j_store import Neo4jStore
from app.rag.semantic_index import IndexRegistry


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str), encoding='utf-8')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot(path):
    value = Neo4jStore.export()
    for node in value['nodes']:
        node['labels'] = sorted(node['labels'])
    for key in ('nodes', 'relationships'):
        value[key].sort(key=lambda x: json.dumps(x, ensure_ascii=False, sort_keys=True, default=str))
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), default=str).encode('utf-8')
    path.write_bytes(gzip.compress(raw))
    return {'sha256': hashlib.sha256(raw).hexdigest(), 'nodes': len(value['nodes']), 'relationships': len(value['relationships'])}


def norm(text):
    return ' '.join(text.split()).casefold()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--uri', default='bolt://127.0.0.1:7688')
    parser.add_argument('--fixture', action='append', type=Path,
                        help='Fixture JSON path (repeatable); defaults to the 60-case core set')
    args = parser.parse_args()
    if args.output.exists():
        raise ValueError('Use a new artifact directory; previous evidence must remain immutable.')
    args.output.mkdir(parents=True)
    settings.neo4j_uri = args.uri
    frozen = []
    hashes = {}
    fixture_paths = args.fixture or [
        ROOT / 'tests/fixtures/graph_retrieval_gold.json',
        ROOT / 'tests/fixtures/graph_retrieval_holdout.json',
    ]
    for fixture_path in fixture_paths:
        path = fixture_path.resolve() if fixture_path.is_absolute() else (ROOT / fixture_path).resolve()
        if not path.is_relative_to(ROOT):
            raise ValueError(f'Fixture must be inside the repository: {fixture_path}')
        name = path.name
        split = 'core' if name in {'graph_retrieval_gold.json', 'graph_retrieval_holdout.json'} else 'supplemental'
        hashes[str(path.relative_to(ROOT))] = sha(path)
        for case in json.loads(path.read_text(encoding='utf-8')):
            if case['kind'] == 'supported':
                source = ROOT / 'data/documents' / case['document']
                if not case.get('source_quote') or norm(case['source_quote']) not in norm(source.read_text(encoding='utf-8')):
                    raise ValueError(f"Invalid source binding for {case['id']}")
                hashes[str(source.relative_to(ROOT))] = sha(source)
            frozen.append(dict(case, split=split))
    if len({c['id'] for c in frozen}) != len(frozen):
        raise ValueError('Duplicate case IDs')
    for path in (ROOT / 'app').rglob('*.py'):
        hashes[str(path.relative_to(ROOT))] = sha(path)
    dump(args.output / 'cases_frozen.json', frozen)
    dump(args.output / 'source_hashes.json', hashes)
    before = snapshot(args.output / 'graph_before.json.gz')
    records = []
    try:
        backend = get_embedding_backend()
        t = time.monotonic()
        backend._ensure_loaded()
        cold_model_ms = (time.monotonic() - t) * 1000
        state = Neo4jStore.state()
        index = IndexRegistry.load_current(settings.neo4j_scope, expected_generation=state['generation'], backend=backend)
        dump(args.output / 'index_manifest.json', index.manifest.to_dict())
        coords = {key: GraphRetrievalCoordinator(backend=backend,
            config=RetrievalConfig.from_settings(strategy=strategy))
            for key, strategy in [('B', 'embedding_only'), ('C', 'embedding_bfs')]}
        dump(args.output / 'config.json', {'retrieval': asdict(coords['C'].config),
            'scope': settings.neo4j_scope, 'cold_model_ms': round(cold_model_ms, 2),
            'llm_calls': 0, 'evaluation_type': 'component, one raw question per requirement',
            'gold_scope': 'historical development/holdout; not a fresh generalization estimate',
            'source_binding': 'contiguous source quote after whitespace/case normalization'})
        warmup_errors = []
        for key, coord in coords.items():
            try:
                coord.retrieve('Pension minimum contribution')
            except Exception as exc:
                warmup_errors.append({'strategy': key, 'error': type(exc).__name__})
        dump(args.output / 'warmup.json', warmup_errors)
        for i, case in enumerate(frozen):
            for key in (('B', 'C') if i % 2 == 0 else ('C', 'B')):
                t = time.monotonic()
                row = {'id': case['id'], 'strategy': key, 'kind': case['kind'], 'split': case['split']}
                try:
                    result = coords[key].retrieve(case['question'])
                    quote = norm(case.get('source_quote', ''))
                    row.update(error=None, context=result.context, trace=result.trace,
                        selected_facts=[asdict(f) for f in result.selected_facts],
                        citation_map=result.citation_map,
                        document_hit=any(f.source_doc == case.get('document') for f in result.selected_facts),
                        quote_in_context=bool(quote) and quote in norm(result.context) and any(
                            f.source_doc == case.get('document') and quote in norm(f.evidence + '\n' + f.chunk_context)
                            for f in result.selected_facts),
                        false_retrieval=case['kind'] != 'supported' and bool(result.selected_facts),
                        citation_identity_valid=set(x['fact_key'] for x in result.citation_map.values()) ==
                            {p['fact_key'] for p in result.trace['evidence_paths'] if p['selected_for_context']})
                except Exception as exc:
                    row.update(error=type(exc).__name__, quote_in_context=False, document_hit=False,
                               false_retrieval=False, citation_identity_valid=None)
                row['elapsed_ms'] = round((time.monotonic() - t) * 1000, 2)
                records.append(row)
                dump(args.output / 'results.json', records)
            print(f"{i + 1}/{len(frozen)} {case['id']}", flush=True)
        summary = {}
        for key in coords:
            rows = [r for r in records if r['strategy'] == key]
            supported = [r for r in rows if r['kind'] == 'supported']
            unknown = [r for r in rows if r['kind'] != 'supported']
            successful = [r for r in rows if r['error'] is None]
            summary[key] = {'total': len(rows), 'errors': sum(r['error'] is not None for r in rows),
                'supported_total': len(supported), 'complete_quote_hits': sum(r['quote_in_context'] for r in supported),
                'supported_quote_recall': sum(r['quote_in_context'] for r in supported) / len(supported),
                'unknown_total': len(unknown), 'unknown_false_retrievals': sum(r['false_retrieval'] for r in unknown),
                'unknown_errors': sum(r['error'] is not None for r in unknown),
                'citation_identity_violations': sum(r['citation_identity_valid'] is False for r in rows),
                'success_p50_ms': round(float(np.percentile([r['elapsed_ms'] for r in successful], 50)), 2) if successful else None,
                'success_p95_ms': round(float(np.percentile([r['elapsed_ms'] for r in successful], 95)), 2) if successful else None,
                'depth2_selected_cases': sum(any(f.get('business_depth') == 2 for f in r.get('selected_facts', [])) for r in rows)}
        summary['answer_quality'] = 'NOT EVALUATED: no LLM calls, no claim correctness inferred from retrieval scores'
        dump(args.output / 'summary.json', summary)
        print(json.dumps(summary, ensure_ascii=True), flush=True)
    finally:
        after = snapshot(args.output / 'graph_after.json.gz')
        dump(args.output / 'graph_verification.json', {'before': before, 'after': after, 'unchanged': before == after})
        changed = [name for name, digest in hashes.items() if sha(ROOT / name) != digest]
        dump(args.output / 'verification.json', {'llm_calls': 0, 'graph_unchanged': before == after,
            'changed_source_files_during_run': changed, 'completed_pairs': len(records) // 2,
            'expected_pairs': len(frozen), 'all_pairs_complete': len(records) == len(frozen) * 2})
        Neo4jStore.close()


if __name__ == '__main__':
    main()
