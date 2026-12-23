"""Evaluate the production Neo4j retrieval without LLM calls or graph writes."""
import json
import math
import statistics
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

from app.config import settings
from app.rag.neo4j_store import Neo4jStore
from app.rag.retrievers import GraphRetriever
from scripts.evaluation_common import supports, validate_gold, evaluation_datasets

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'data/graph_optimization'


def run():
    started = Neo4jStore.fingerprint()
    report = {'graph_store':'neo4j','engine':'graph-neo4j-ranked-v4','graph_fingerprint':started,
              'created_at':datetime.now(timezone.utc).isoformat(),'counts':Neo4jStore.stats(),'datasets':{}}
    queries = {
        'missing_subject':"MATCH (f:HRGraphV2:Fact {scope:$scope}) WHERE NOT EXISTS { MATCH (:Entity)-[:SUBJECT_OF]->(f) } RETURN count(f) AS count",
        'missing_object':"MATCH (f:HRGraphV2:Fact {scope:$scope}) WHERE NOT EXISTS { MATCH (f)-[:OBJECT]->(:Entity) } RETURN count(f) AS count",
        'missing_provenance':"MATCH (f:HRGraphV2:Fact {scope:$scope}) WHERE NOT EXISTS { MATCH (:HRGraphV2:Document {scope:$scope})-[:CONTAINS]->(:Chunk)-[:SUPPORTS]->(f) } RETURN count(f) AS count",
        'orphan_entities':"MATCH (e:HRGraphV2:Entity {scope:$scope}) WHERE NOT (e)--() RETURN count(e) AS count",
        'bad_endpoints':"MATCH (s:Entity)-[:SUBJECT_OF]->(f:HRGraphV2:Fact {scope:$scope})-[:OBJECT]->(t:Entity) WHERE s.entity_id<>f.source_entity_id OR t.entity_id<>f.target_entity_id OR s.scope<>$scope OR t.scope<>$scope RETURN count(f) AS count",
        'bad_provenance':"MATCH (d:Document)-[:CONTAINS]->(c:Chunk)-[:SUPPORTS]->(f:HRGraphV2:Fact {scope:$scope}) WHERE d.scope<>$scope OR c.scope<>$scope OR d.document_id<>f.document_id OR c.chunk_id<>f.chunk_id OR c.version<>f.version OR d.version<>f.version OR c.status<>f.status OR d.status<>f.status RETURN count(f) AS count",
        'empty_chunks':"MATCH (c:HRGraphV2:Chunk {scope:$scope}) WHERE coalesce(c.content,'')='' RETURN count(c) AS count",
        'missing_aliases':"MATCH (e:HRGraphV2:Entity {scope:$scope}) WHERE size(coalesce(e.aliases,[]))=0 RETURN count(e) AS count",
    }
    report['integrity'] = {key:Neo4jStore.query(cypher)[0]['count'] for key,cypher in queries.items()}
    indexed = [r['f'] for r in Neo4jStore.query('''MATCH (d:HRGraphV2:Document {scope:$scope})-[:CONTAINS]->(c:Chunk)-[:SUPPORTS]->(f:Fact)
        WHERE d.status='approved' AND c.status='approved' AND f.status='approved' RETURN properties(f) AS f''')]
    all_cases = []
    for name,filename in evaluation_datasets(settings.documents_dir):
        cases = json.loads((ROOT/'tests/fixtures'/filename).read_text(encoding='utf-8'))
        validate_gold(cases,settings.documents_dir)
        all_cases.extend(cases)
        rows = []
        for case in cases:
            start = perf_counter()
            hits = [asdict(f) for f in GraphRetriever.search_graph(case['question'])]
            row = {'id':case['id'],'kind':case['kind'],'hits':hits,'latency_ms':round((perf_counter()-start)*1000,2)}
            if case['kind']=='supported':
                positions = [i for i,f in enumerate(hits,1) if supports(case,f)]
                row.update(rank=positions[0] if positions else None,evidence_available=any(supports(case,f) for f in indexed))
            rows.append(row)
        supported = [r for r in rows if r['kind']=='supported']
        report['datasets'][name] = {'cases':rows,'metrics':{
            'supported':len(supported),'hit_at_15':sum(r['rank'] is not None for r in supported),
            'hit_at_5':sum(r['rank'] is not None and r['rank']<=5 for r in supported),
            'hit_at_1':sum(r['rank']==1 for r in supported),
            'mrr':round(sum(1/r['rank'] if r['rank'] else 0 for r in supported)/len(supported),4),
            'evidence_available':sum(r['evidence_available'] for r in supported),
            'median_ms':round(statistics.median(r['latency_ms'] for r in rows),2)}}
        print(f"Neo4j primary {name}: {report['datasets'][name]['metrics']}",flush=True)
    def probe(case):
        start = perf_counter()
        try:
            GraphRetriever.search_graph(case['question'])
            return {'id':case['id'],'ms':round((perf_counter()-start)*1000,2),'ok':True}
        except Exception as exc:
            return {'id':case['id'],'ok':False,'error_type':type(exc).__name__}
    with ThreadPoolExecutor(max_workers=4) as pool:
        samples = list(pool.map(probe,all_cases[:12]*2))
    times = sorted(r['ms'] for r in samples if r['ok'])
    report['concurrency'] = {'requests':len(samples),'workers':4,'errors':sum(not r['ok'] for r in samples),
                             'median_ms':round(statistics.median(times),2) if times else None,
                             'p95_ms':times[math.ceil(len(times)*.95)-1] if times else None}
    report['graph_unchanged'] = started==Neo4jStore.fingerprint()
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/'neo4j_primary_evaluation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    lines = ['# Đánh giá Neo4j primary', '',
             'Retrieval chạy đúng code production qua Neo4j; không dùng SQLite, không gọi LLM và không thay graph trong bài đo.',
             f"Fingerprint: {started}; graph giữ nguyên trong lượt đo: {report['graph_unchanged']}.",
             f"Toàn vẹn: {report['integrity']}", '',
             '| Bộ | Có evidence | Hit@15 | Hit@5 | Hit@1 | MRR | Median ms |',
             '| --- | ---: | ---: | ---: | ---: | ---: | ---: |']
    for name,data in report['datasets'].items():
        m=data['metrics'];n=m['supported']
        lines.append(f"| {name} | {m['evidence_available']}/{n} | {m['hit_at_15']}/{n} | {m['hit_at_5']}/{n} | {m['hit_at_1']}/{n} | {m['mrr']} | {m['median_ms']} |")
    lines += ['',f"Tải sau warm-up: {report['concurrency']}",
              'Đây là kiểm tra retrieval, không phải điểm câu trả lời LLM. Các câu kiểm tra này đã được dùng khi phát triển; cần tập kiểm định độc lập để đánh giá khả năng tổng quát.',
              'Neo4j là nguồn chính cho ingest, facts, provenance, aliases và metadata. Không có fallback SQLite. Các kết quả Codex/Gemini trước migration là lịch sử.', '']
    (OUT/'neo4j_primary_evaluation.md').write_text('\n'.join(lines),encoding='utf-8')
    return report


if __name__=='__main__':
    try:
        run()
    finally:
        Neo4jStore.close()
