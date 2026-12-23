"""Test the 5 user queries in hr-pilot-app to see candidate scores and matches."""
from app.rag.service import HRKnowledgeBase
from app.rag.semantic_index import IndexRegistry
from app.rag.embeddings import get_embedding_backend
from app.rag.semantic_linking import get_semantic_candidates
from app.rag.graph_retrieval import GraphRetrievalCoordinator, RetrievalConfig
from app.config import settings

queries = [
    "Trong bài thi demo EX-01, phiếu S001 chọn A, C, C, D được bao nhiêu điểm?",
    "Buổi học bắt đầu 08:00, server nhận lượt quét đúng 08:10 thì có bị tính đi muộn không?",
    "Smart Classroom tính tỷ lệ chuyên cần thế nào, và xử lý EXCUSED ra sao?",
    "Điểm OCR của sinh viên có được công bố ngay sau khi chấm nháp không?",
    "Theo báo cáo Smart Classroom, nhân viên được nghỉ phép bao nhiêu ngày mỗi năm?",
]

backend = get_embedding_backend()
idx = IndexRegistry.load_current('hr-pilot', backend=backend)

print(f"=== TESTING 5 QUERIES (score_threshold={settings.graph_semantic_score_threshold}) ===")

for i, q in enumerate(queries, 1):
    print(f"\n--- QUERY {i}: {q} ---")
    cands, trace = get_semantic_candidates(
        q, idx, backend, limit=10,
        score_threshold=settings.graph_semantic_score_threshold,
        ambiguity_margin=settings.graph_semantic_ambiguity_margin
    )
    print(f"Candidates found: {len(cands)}")
    for rank, c in enumerate(cands, 1):
        doc = c.metadata.get('source_doc') or c.metadata.get('supporting_doc') or ''
        print(f"  [{rank}] kind={c.kind}, score={c.score:.4f}, id={c.identity}, doc={doc}")
        if c.kind == 'fact':
            print(f"      evidence: {c.metadata.get('evidence', '')[:120]}")
        else:
            print(f"      entity: {c.metadata.get('name', '')} ({c.metadata.get('kind', '')})")

    # Also test with coordinator
    coord = GraphRetrievalCoordinator(
        config=RetrievalConfig.from_settings(
            strategy="embedding_bfs",
            result_limit=10,
        ),
        scope="hr-pilot"
    )
    res = coord.retrieve(q)
    print(f"Coordinator facts: {len(res.facts)}, selected: {len(res.selected_facts)}, stop_reason={res.trace.get('stop_reason')}")
    for j, f in enumerate(res.selected_facts, 1):
        print(f"  Selected [{j}]: doc={f.source_doc}, cit={f.citation}, score={f.score:.4f}, path={f.retrieval_path}, depth={f.business_depth}")
        print(f"      evidence: {f.evidence[:140]}")
