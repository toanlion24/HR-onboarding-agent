"""Paired RAG/GraphRAG evaluation; gold evidence is used only for scoring.

Retrieval-only by default. --answers uses one shared prompt/gateway with fallback
disabled. The GraphRAG production planner and answer repairs are intentionally
excluded to isolate retrieval. Existing production chat remains unchanged.
"""
import argparse
import json
import random
from dataclasses import asdict
from pathlib import Path
from time import perf_counter, sleep

import numpy as np

from app.config import settings
from app.rag.embeddings import get_embedding_backend
from app.rag.vector_index import VectorIndex, corpus_snapshot, sha256
from app.rag.vector_retrieval import VectorRetriever, pack_context
from scripts.evaluation_common import normalized_text, validate_gold

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_FIXTURES = [ROOT / 'tests' / 'fixtures' / name for name in (
    'graph_retrieval_gold.json', 'graph_retrieval_holdout.json',
    'extended_benchmark.json', 'graph_optimization_holdout.json')]


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str), encoding='utf-8')


def evidence_metrics(case, sources):
    if case['kind'] != 'supported':
        return {'has_context_for_unsupported': bool(sources)}
    gold = case.get('gold_evidence') or [case]
    ranks, covered = [], []
    for item in gold:
        matches = [i for i, s in enumerate(sources, 1) if s['source'] == item['document']]
        ranks.append(1 / matches[0] if matches else 0)
        covered.append(any(s['source'] == item['document'] and
            normalized_text(item['source_quote']) in normalized_text(s['content']) for s in sources))
    return dict(source_hit=all(ranks), reciprocal_rank=sum(ranks)/len(ranks),
                exact_evidence_hit=all(covered), evidence_coverage=sum(covered)/len(covered))


def summarize(records):
    result = {}
    for mode in sorted({r['mode'] for r in records}):
        mode_rows = [r for r in records if r['mode'] == mode]
        groups = {'all': mode_rows}
        for field in ('language', 'kind', 'topic', 'question_type'):
            if not all(field in r for r in mode_rows):
                continue
            for value in sorted({r[field] for r in mode_rows}):
                groups[f'{field}:{value}'] = [r for r in mode_rows if r[field] == value]
        result[mode] = {}
        for name, rows in groups.items():
            good = [r for r in rows if 'error' not in r]
            supported = [r for r in good if r['kind'] == 'supported']
            unsupported = [r for r in good if r['kind'] != 'supported']
            def mean(items, key):
                return round(sum(float(r['metrics'][key]) for r in items) / len(items), 4) if items else None
            latency = [r['retrieval_ms'] for r in good]
            result[mode][name] = dict(total=len(rows), errors=len(rows)-len(good),
                supported_scored=len(supported), unsupported_scored=len(unsupported),
                source_hit_rate=mean(supported, 'source_hit'),
                exact_evidence_recall=mean(supported, 'exact_evidence_hit'),
                evidence_coverage=round(sum(r['metrics'].get('evidence_coverage',
                    float(r['metrics']['exact_evidence_hit'])) for r in supported)/len(supported), 4)
                    if supported else None,
                source_mrr=mean(supported, 'reciprocal_rank'),
                unsupported_context_rate=mean(unsupported, 'has_context_for_unsupported'),
                retrieval_p50_ms=round(float(np.percentile(latency, 50)), 2) if latency else None,
                retrieval_p95_ms=round(float(np.percentile(latency, 95)), 2) if latency else None)
    return result


def graph_hits(result):
    # Preserve original passage text; no gold source/answer influences retrieval.
    hits = [dict(source=f.source_doc, title=f.source_doc,
        content=f.chunk_context or f.evidence, evidence=f.evidence, citation=f.citation,
        document_id=f.document_id, chunk_id=f.chunk_id, score=f.score,
        version=f.version, organization=f.organization, country=f.country,
        policy_type=f.policy_type, business_depth=f.business_depth) for f in result.selected_facts]
    seen, unique = set(), []
    for hit in hits:
        key = (hit['source'], hit['content'])
        if key not in seen:
            seen.add(key)
            unique.append(hit)
    return unique


def assert_graph_corpus(index, store):
    rows = store.query('''MATCH (d:HRGraphV2:Document {scope:$scope})
        RETURN d.source AS source, d.source_sha256 AS digest, d.status AS status''')
    active = {r['source']: r['digest'] for r in rows if r['status'] == 'approved'}
    expected = {c['source']: c['source_sha256'] for c in index.chunks}
    if active != expected:
        missing = sorted(set(expected)-set(active))
        extra = sorted(set(active)-set(expected))
        different = sorted(k for k in set(active) & set(expected) if active[k] != expected[k])
        raise ValueError(f'Graph/vector corpus mismatch: missing={missing}, extra={extra}, changed={different}. '
                         'Use the same corpus before comparing; no automatic graph reindex is performed.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixture', type=Path, action='append')
    parser.add_argument('--modes', nargs='+', choices=['rag', 'graphrag', 'graph_no_bfs'],
                        default=['rag', 'graphrag'])
    parser.add_argument('--answers', action='store_true', help='Call the configured LLM; consumes API quota')
    parser.add_argument('--limit', type=int)
    parser.add_argument('--uri', help='Neo4j URI override')
    parser.add_argument('--top-k', type=int, default=settings.rag_top_k)
    parser.add_argument('--rag-threshold', type=float, default=settings.rag_score_threshold)
    parser.add_argument('--context-max-chars', type=int, default=settings.rag_context_max_chars)
    parser.add_argument('--max-output-tokens', type=int, default=1024)
    parser.add_argument('--answer-interval-seconds', type=float, default=6,
                        help='Minimum interval between answer API calls; reduces provider RPM limits')
    parser.add_argument('--graph-timeout-ms', type=int, default=15000)
    parser.add_argument('--seed', type=int, default=42)
    args = parser.parse_args()
    if ((args.limit is not None and args.limit < 1) or args.context_max_chars < 1000
            or args.max_output_tokens < 1 or not 0 <= args.answer_interval_seconds <= 60):
        parser.error('Limits must be positive and context budget >= 1000 characters')
    if args.output.exists():
        parser.error('Use a new output directory; existing results are never overwritten')
    if args.uri:
        settings.neo4j_uri = args.uri
    # A benchmark is read-only; do not rebuild graph indices mid-run.
    settings.auto_recover_index = False
    fixtures = args.fixture or DEFAULT_FIXTURES
    cases = [dict(c, fixture=str(f)) for f in fixtures for c in json.loads(f.read_text(encoding='utf-8'))]
    validate_gold(cases, settings.documents_dir)
    for case in cases:
        for number, item in enumerate(case.get('gold_evidence', [])):
            validate_gold([dict(item, id=f'{case["id"]}:{number}', kind='supported')], settings.documents_dir)
    if args.limit:
        cases = cases[:args.limit]
    args.output.mkdir(parents=True)
    records, service, store, graph_before = [], None, None, None
    completed = False
    try:
        before = corpus_snapshot(settings.documents_dir)
        backend = get_embedding_backend()
        cold = perf_counter()
        backend.encode_queries(['pension'])
        cold_ms = (perf_counter()-cold)*1000
        index = VectorIndex.load(backend)
        retriever = VectorRetriever(backend)
        coords = {}
        if any(m != 'rag' for m in args.modes):
            from app.rag.graph_retrieval import GraphRetrievalCoordinator, RetrievalConfig
            from app.rag.neo4j_store import Neo4jStore
            from app.rag.semantic_index import IndexRegistry
            store = Neo4jStore
            graph_before = store.fingerprint()
            assert_graph_corpus(index, store)
            state = store.state()
            graph_index = IndexRegistry.load_current(settings.neo4j_scope,
                expected_generation=state['generation'], backend=backend)
            if graph_index is None:
                raise ValueError('Graph semantic index is missing')
            write_json(args.output / 'graph_index_manifest.json', graph_index.manifest.to_dict())
            for mode in args.modes:
                if mode != 'rag':
                    coords[mode] = GraphRetrievalCoordinator(backend=backend,
                        config=RetrievalConfig.from_settings(
                            strategy='embedding_only' if mode == 'graph_no_bfs' else 'embedding_bfs',
                            result_limit=args.top_k, context_max_chars=args.context_max_chars,
                            max_elapsed_ms=args.graph_timeout_ms))
            # Warm graph query plans before measured requests.
            for coord in coords.values():
                coord.retrieve('pension')
        if args.answers:
            from app.rag.rag_service import RAGService
            service = RAGService()
        write_json(args.output / 'cases.json', cases)
        write_json(args.output / 'config.json', dict(
            arguments=vars(args), corpus=before, vector_index=index.manifest,
            graph_fingerprint=graph_before, graph_configs={m: asdict(c.config) for m, c in coords.items()},
            fixture_hashes={str(f): sha256(f.read_bytes()) for f in fixtures},
            runtime_hashes={str(p.relative_to(ROOT)): sha256(p.read_bytes())
                for folder in ('app', 'scripts') for p in (ROOT / folder).rglob('*.py')},
            embedding_cold_ms=cold_ms, answer_model=settings.llm_model,
            provider_host=__import__('urllib.parse', fromlist=['urlsplit']).urlsplit(settings.llm_base_url).hostname,
            generation_temperature=.2, reasoning_effort=settings.llm_reasoning_effort,
            answer_prompt='shared SYSTEM_PROMPT; no planner, no graph answer repairs; no provider fallback',
            context_budget_unit='characters; equal ceiling, not equal LLM token count',
            caveat='Historical fixtures were used in development; not an independent generalization test.'))
        rng = random.Random(args.seed)
        last_answer_call = -float('inf')
        with (args.output / 'records.jsonl').open('x', encoding='utf-8') as output:
            for case in cases:
                modes = list(dict.fromkeys(args.modes))
                rng.shuffle(modes)
                for mode in modes:
                    started = perf_counter()
                    record = dict(id=case['id'], mode=mode,
                        **{k: case.get(k, 'unknown') for k in ('language', 'kind', 'topic', 'question_type')})
                    try:
                        if mode == 'rag':
                            result = retriever.retrieve(case['question'], top_k=args.top_k,
                                threshold=args.rag_threshold, max_chars=args.context_max_chars)
                            hits, trace = result['hits'], result['trace']
                        else:
                            result = coords[mode].retrieve(case['question'])
                            hits, trace = graph_hits(result), result.trace
                        context, sources = pack_context(hits, args.context_max_chars)
                        record.update(retrieval_ms=round((perf_counter()-started)*1000, 2),
                            context=context, sources=sources, trace=trace,
                            metrics=evidence_metrics(case, sources))
                        if service:
                            if context and sources:
                                delay = args.answer_interval_seconds - (perf_counter()-last_answer_call)
                                if delay > 0:
                                    sleep(delay)
                                last_answer_call = perf_counter()
                            answer_started = perf_counter()
                            record['answer'] = service.generate(case['question'], context, sources,
                                allow_fallback=False, max_tokens=args.max_output_tokens)
                            record['generation_ms'] = round((perf_counter()-answer_started)*1000, 2)
                    except Exception as exc:
                        record['error'] = {'type': type(exc).__name__, 'message': str(exc)}
                    record['total_ms'] = round((perf_counter()-started)*1000, 2)
                    records.append(record)
                    output.write(json.dumps(record, ensure_ascii=False, default=str)+'\n')
                    output.flush()
                    print(f'{len(records)}/{len(cases)*len(set(args.modes))} {mode}: {case["id"]}'
                          + (' ERROR' if 'error' in record else ''), flush=True)
        if corpus_snapshot(settings.documents_dir) != before:
            raise ValueError('Corpus changed during benchmark; results invalid')
        if VectorIndex.load(backend).manifest['build_id'] != index.manifest['build_id']:
            raise ValueError('Vector index changed during benchmark; results invalid')
        if store and store.fingerprint() != graph_before:
            raise ValueError('Graph changed during benchmark; results invalid')
        completed = not any('error' in r for r in records)
        summary = summarize(records)
        write_json(args.output / 'summary.json', summary)
        report = ['# RAG / GraphRAG comparison', '',
            'Retrieval metrics use only evidence actually included in context. Errors are shown separately.', '',
            '| Mode | Cases | Errors | Source hit | Exact evidence | MRR | Unsupported context | p50 / p95 ms |',
            '|---|---:|---:|---:|---:|---:|---:|---:|']
        for mode, groups in summary.items():
            r = groups['all']
            report.append(f'| {mode} | {r["total"]} | {r["errors"]} | {r["source_hit_rate"]} | '
                f'{r["exact_evidence_recall"]} | {r["source_mrr"]} | {r["unsupported_context_rate"]} | '
                f'{r["retrieval_p50_ms"]} / {r["retrieval_p95_ms"]} |')
        report += ['', 'Unsupported context rate measures retrieval, not answer/refusal correctness.',
            'Answer correctness, conditions, citation support and refusal require human review.',
            'The shared budget is characters, not model tokens; provider usage is recorded for answer runs.',
            'These historical fixtures do not provide an independent generalization estimate.']
        (args.output / 'report.md').write_text('\n'.join(report)+'\n', encoding='utf-8')
        if service:
            blind, mapping = [], []
            shuffled = [r for r in records if 'answer' in r]
            rng.shuffle(shuffled)
            questions = {c['id']: c['question'] for c in cases}
            for i, r in enumerate(shuffled, 1):
                key = f'review-{i:04d}'
                blind.append(dict(review_id=key, question=questions[r['id']], answer=r['answer']['answer'],
                    sources=[{k: s.get(k) for k in ('source', 'content', 'citation_id')} for s in r['sources']],
                    correctness=None, completeness=None, citation_support=None, refusal_correctness=None, notes=''))
                mapping.append(dict(review_id=key, case_id=r['id'], mode=r['mode']))
            write_json(args.output / 'blind_review.json', blind)
            write_json(args.output / 'review_mapping.json', mapping)
    finally:
        write_json(args.output / 'status.json', dict(valid=completed, records=len(records),
            expected=len(cases)*len(set(args.modes))))
        if service:
            service.close()
        if store:
            store.close()
    if not completed:
        raise SystemExit('Benchmark has errors; inspect records.jsonl. Do not interpret as a complete comparison.')


if __name__ == '__main__':
    main()
