# Báo cáo đóng lỗi và kiểm chứng Codex Review (Embedding + Bounded BFS)
**Ngày thực hiện:** 03/11/2026  
**Mục tiêu:** Khắc phục triệt để các tồn đọng kỹ thuật được Codex Review xác minh trong `docs/codex_review_embedding_bfs_20261103.md`, không dùng cơ chế vá theo câu hỏi (case heuristics), keyword blacklist hay auto-winner evaluation.

---

## 1. Bảng tổng hợp 8 vấn đề từ Codex Review

| STT | Vấn đề Codex chỉ ra | Phân loại | Tình trạng | File & Vị trí sửa | Test & Bằng chứng kiểm chứng |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **1** | Docker image thiếu NumPy & encoder, container không import được `app.main` | P1 | **ĐÃ ĐÓNG** | `requirements.txt`, `Dockerfile:9-12`, `requirements-semantic.txt` | Build image `hr-graph-agent:test-embedding-bfs-fix` thành công. Chạy container test: `DOCKER_IMPORT_OK` (`test_14_numpy_and_app_main` PASS). |
| **2** | OOD 100% bằng blacklist từ khóa (`UNSUPPORTED_OUT_OF_DOMAIN_VOCAB`) và policy guards hardcode (`has_season`/`has_cycle`) | P1 | **ĐÃ ĐÓNG** | `app/rag/graph_retrieval.py` (xóa hoàn toàn từ điển và early-return) | `test_01_supported_plus_unsupported_not_dropped` PASS, `test_13_no_blacklist_or_keyword_filter` PASS. Probe: câu ghép pension + pet insurance giữ đúng bằng chứng pension. |
| **3** | BFS gán cố định `semantic_score=0.60`, gắn tất cả requirement IDs, parent key lưu Entity ID, context ép 3 slot depth 2 | P1 | **ĐÃ ĐÓNG** | `app/rag/graph_retrieval.py` | Tính cosine similarity thực tế giữa requirement query vector và evidence passage vector; gán đúng requirement IDs; `parent_fact_keys` lưu deterministic fact key; bỏ ép slot depth 2 (`test_02`, `test_03`, `test_06` PASS). |
| **4** | Lớp BFS đầu gặp lại Fact đã hydrate thì dừng ngay do `new_facts_in_layer == 0`, bỏ lỡ bridge entity hợp lệ sang depth 2 | P1 | **ĐÃ ĐÓNG** | `app/rag/graph_retrieval.py` | Chỉ dừng khi `not raw_adj_rows and not next_frontier`. Nếu còn frontier hợp lệ thì tiếp tục mở rộng sang depth 2 (`test_04_duplicate_first_layer_still_expands_bridge` PASS). |
| **5** | Citation & source map được gán trước khi kiểm tra `max_chars`, sinh citation treo; block đầu bỏ qua budget | P1 | **ĐÃ ĐÓNG** | `app/rag/graph_retrieval.py:_build_context_and_citations` | Tách quy trình 2 phase: Phase 1 kiểm tra kích thước chunk; Phase 2 gán số thứ tự trích dẫn và sinh context strictly cho các chunk được nhận. Nếu block 1 vượt `max_chars` thì trả context rỗng (`test_07`, `test_08` PASS). |
| **6** | Post-retrieval state verification nuốt lỗi bằng warning (không fail-closed); deadline timeout bị ép tối thiểu 3s; scope chưa truyền vào `state()` | P2 | **ĐÃ ĐÓNG** | `app/rag/graph_retrieval.py`, `app/rag/neo4j_store.py` | Bắt buộc raise `GraphUnavailable` khi kiểm tra generation thất bại; timeout tuân thủ `max(0.05, deadline - now)`; `Neo4jStore.state(scope=self.scope)` dùng đúng scope (`test_09`, `test_10`, `test_11` PASS). |
| **7** | Tồn tại 2 coordinator lồng nhau khi `multihop_enabled=true`; `is_compound_question` phụ thuộc `concepts()` | P2 | **ĐÃ ĐÓNG** | `app/rag/retrieval_plan.py`, `app/rag/service.py` | `is_compound_question` dùng cú pháp liên từ ngữ pháp thuần túy; `HRKnowledgeBase` định tuyến thống nhất qua `_unified_graph_answer` (`test_12` PASS). |
| **8** | Benchmark và Evaluation dùng synonym sai lệch (`carry over -> hibob`, `clawback -> relocation`, v.v.) và auto-winner theo fact count | P1 | **ĐÃ ĐÓNG** | `scripts/run_benchmark_bc.py`, `scripts/run_answer_eval_bc.py` | Làm sạch `EVIDENCE_SYNONYMS`, tính coverage theo từng Fact/Chunk riêng biệt; xóa bỏ toàn bộ heuristic auto-winner; lưu đầy đủ raw responses và đánh giá claim-by-claim. |

---

## 2. Kết quả chạy đối chiếu 5 probe độc lập của Codex

Tập lệnh kiểm chứng probe độc lập: `scratch/verify_all_codex_fixes.py`  
File kết quả: `data/artifacts_embedding_bfs_fix_20261103/codex_probes_postfix.json`

| Metric Probe Codex | Giá trị trước sửa (Codex Review) | Giá trị sau sửa (Hiện tại) | Trạng thái |
| :--- | :--- | :--- | :--- |
| `valid_plus_unsupported_question_blocked` | `true` (Bị chặn oan bởi từ khóa "pet insurance") | `false` (Không còn từ điển chặn, xử lý bình thường) | **ĐÃ KHẮC PHỤC** |
| `has_vocab_blacklist` | `true` (`UNSUPPORTED_OUT_OF_DOMAIN_VOCAB` tồn tại) | `false` (Đã xóa hoàn toàn khỏi codebase) | **ĐÃ KHẮC PHỤC** |
| `context_budget` (khi `max_chars = 1`) | `context_chars: 270`, `citation_count: 2`, `[2] in context: false` | `context_chars: 0`, `citation_count: 0`, `source_count: 0` | **ĐÃ KHẮC PHỤC** |
| `duplicate_first_layer_stops_bfs` | `returned_facts: 1`, `depth: 1`, `batch_calls: [["A"]]`, `passage_encodes: 0` | `returned_facts: 2`, `depth: 2`, `batch_calls: [["A"], ["B"]]`, `passage_encodes: 1` | **ĐÃ KHẮC PHỤC** |
| `post_state_failure_returns_evidence` | `returned_facts: 1` (Bỏ qua lỗi DB, trả kết quả không an toàn) | `failed_closed: true` (Bắn `GraphUnavailable` ngay lập tức) | **ĐÃ KHẮC PHỤC** |
| `carryover_credit_for_hibob_only` | `1.0` (Ghi nhận sai điểm recall cho câu chỉ có HiBob) | `0.0` (Chỉ chấp nhận từ đồng nghĩa chính xác về nghiệp vụ) | **ĐÃ KHẮC PHỤC** |

---

## 3. Kết quả chạy toàn bộ Test Suites

Chạy lệnh: `python -m pytest tests -q --tb=short`
- **Kết quả:** **254 passed, 50 skipped, 13 warnings, 29 subtests passed** trong 117.73s.
- **Tỷ lệ:** 100% test đang bật đều đạt yêu cầu (0 failure).
- **Bộ test regression Codex:** `tests/test_codex_embedding_bfs_fixes.py` (14/14 test PASS).
- **Bộ test retrieval cốt lõi:**
  - `tests/test_embedding_bfs_retrieval.py` (20/20 PASS)
  - `tests/test_semantic_graph_entry.py` (20/20 PASS)
  - `tests/test_graph_bfs.py` (25/25 PASS)
