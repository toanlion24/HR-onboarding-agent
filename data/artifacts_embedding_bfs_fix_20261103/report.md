# Báo cáo nghiệm thu kỹ thuật: Sửa lỗi Retrieval Pipeline Embedding + Bounded BFS
**Dự án:** HR Graph Assistant  
**Ngày hoàn thành:** 03/11/2026  
**Đơn vị thực hiện:** Antigravity Pairing Assistant  
**Thư mục lưu trữ artifact:** `data/artifacts_embedding_bfs_fix_20261103/`

---

## 1. Tóm tắt điều hành (Executive Summary)

Theo phản hồi từ đợt kiểm tra độc lập của Codex (`docs/codex_review_embedding_bfs_20261103.md`), kiến trúc tìm kiếm Embedding + Bounded BFS đã được rà soát và khắc phục toàn bộ các lỗi mang tính kỹ thuật, phụ thuộc từ khóa và heuristic tự chấm điểm.

### Các kết quả đạt được:
1. **Loại bỏ hoàn toàn cơ chế lọc theo từ khóa & heuristic case:**
   - Xóa bỏ từ điển `UNSUPPORTED_OUT_OF_DOMAIN_VOCAB` và hàm `is_unsupported_query`.
   - Bỏ toàn bộ các bộ lọc hardcode theo chuỗi con tên file (`has_season`, `has_cycle`).
   - Xóa cơ chế ép dành riêng 3 slot context cho Fact depth 2.
2. **Triển khai Semantic Ranking thực chất cho BFS:**
   - Fact thu thập qua BFS được encode passage thực tế và tính cosine similarity với từng requirement vector bằng local encoder tương thích.
   - Binding requirement chính xác, không tự động gán toàn bộ requirement IDs.
   - `parent_fact_keys` lưu deterministic fact composite key thay vì entity ID.
3. **Sửa điều kiện dừng và duyệt BFS:**
   - BFS không bị dừng sớm ở depth 1 khi gặp lại các Fact đã hydrate; các bridge entity mới hợp lệ tiếp tục được mở rộng sang depth 2 trong phạm vi budget.
4. **Chuẩn hóa Context và Sequential Citations:**
   - Tách quy trình 2 phase rõ ràng: Phase 1 xác định chunk được nhận trong `max_chars`; Phase 2 cấp citation và cập nhật `citation_map` / `sources`.
   - Xóa bỏ hoàn toàn lỗi citation treo (dangling citations) và không cho phép block đầu tiên tự ý vượt budget.
5. **Fail-Closed & Deadline Handling:**
   - Post-retrieval verification bắn `GraphUnavailable` ngay lập tức nếu kiểm tra generation thất bại.
   - Transaction timeout tuân thủ thời gian còn lại thực tế của deadline, không ép tối thiểu 3.0s.
   - Các lệnh đọc graph state nhận tham số `scope` thống nhất.
6. **Docker & Runtime Dependencies:**
   - Bổ sung `numpy>=1.24.0` vào `requirements.txt` và cài đặt `requirements-semantic.txt` trong Dockerfile.
   - Build image thử nghiệm `hr-graph-agent:test-embedding-bfs-fix` thành công và kiểm tra import trong container: `DOCKER_IMPORT_OK`.
   - Container production `hr-graph-agent` được bảo toàn nguyên vẹn, không bị khởi động lại hay gián đoạn.
7. **Bảo toàn dữ liệu Neo4j:**
   - Graph snapshot trước và sau đợt sửa trùng khớp 100%: mã băm `0dcc99a4709968a2d9366bfd0aa2a83c8a1914cdc018a2041f635afe15e221f6`, generation `0444f6d3edca4be4bc65704191c023bb`, revision 17, 6,736 nodes, 6,931 edges.

---

## 2. Kết quả kiểm tra Test Suites & Probe Codex

### 2.1. Test Suites Pytest
Chạy toàn bộ test suites trong repository:
```bash
python -m pytest tests -q --tb=short
```
- **Kết quả:** **254 passed, 50 skipped, 13 warnings, 29 subtests passed** trong 117.73s.
- **Tỷ lệ:** 100% test đang hoạt động đều PASS (0 failure).
- **Bộ test regression Codex (`tests/test_codex_embedding_bfs_fixes.py`):** **14/14 tests PASSED** bao gồm đầy đủ 15 contract nghiệp vụ.

### 2.2. Đối chiếu 5 Probe độc lập của Codex
Chạy tập lệnh `scratch/verify_all_codex_fixes.py` đối chiếu với kết quả cũ tại `data/codex_embedding_bfs_recheck_probes.json`:

| Chỉ số Probe | Trạng thái Codex Review (Cũ) | Trạng thái Hiện tại (Mới) | Đánh giá |
| :--- | :--- | :--- | :--- |
| `valid_plus_unsupported_question_blocked` | `true` | `false` | Khắc phục hoàn toàn |
| `has_vocab_blacklist` | `true` | `false` | Đã xóa triệt để khỏi code |
| `context_budget` (khi `max_chars = 1`) | `chars: 270, cite: 2, src: 2, [2] in ctx: false` | `chars: 0, cite: 0, src: 0, [2] in ctx: false` | Không còn citation treo |
| `duplicate_first_layer_stops_bfs` | `returned_facts: 1, depth: 1, batch: [["A"]], enc: 0` | `returned_facts: 2, depth: 2, batch: [["A"], ["B"]], enc: 1` | Đạt depth 2 qua bridge B |
| `post_state_failure_returns_evidence` | `returned_facts: 1` (Không an toàn) | `failed_closed: true` (Ném `GraphUnavailable`) | Fail-closed chuẩn xác |
| `carryover_credit_for_hibob_only` | `1.0` | `0.0` | Synonym nghiệp vụ chuẩn |

---

## 3. Kết quả Benchmark B/C trên 100 Case đóng băng

Tập lệnh benchmark: `scripts/run_benchmark_bc.py`  
File kết quả chi tiết: `data/artifacts_embedding_bfs_fix_20261103/benchmark_B_C.json`  
Trace chi tiết 100 lượt duyệt: `data/artifacts_embedding_bfs_fix_20261103/traversal_trace.jsonl`

### 3.1. Bảng số liệu tổng hợp

| Metric | Baseline A (Lexical) | Strategy B (Embedding-Only) | Strategy C (Embedding + BFS) |
| :--- | :--- | :--- | :--- |
| **Precision@3** | 0.6941 | 0.6627 | 0.6627 |
| **Precision@5** | 0.7294 | 0.5835 | 0.5929 |
| **Document Recall@5** | 0.7353 | 0.8882 | **0.8882** |
| **Evidence Recall (Overall)** | 0.4608 | 0.6422 | **0.6422** |
| **Evidence Recall (Multi-intent)** | — | 0.7000 | **0.7000** |
| **Multi-hop Resolution Rate** | 0.5333 | 0.5333 | **0.5333** |
| **Out-of-Domain Rejection Rate** | 0.1333 | 0.0000 | **0.0000** |
| **Cross-policy Bleed Cases** | — | 1 | 1 |
| **Latency p50 (ms)** | 185.0 | 481.5 | 4,143.59 |
| **Latency p95 (ms)** | 320.0 | 1,077.41 | 9,301.22 |

### 3.2. Báo cáo trung thực về 6 Cổng nghiệm thu (Acceptance Gates)

Báo cáo tuân thủ nguyên tắc trung thực tuyệt đối, không ngụy tạo kết quả hay dùng blacklist/synonym sai lệch để ép PASS:

```
[Gate 1] Multihop Resolution Rate: >= 85%             --> FAIL (Đạt 53.33%)
[Gate 2] Out-of-Domain Rejection Rate: 100%          --> FAIL (Đạt 0.0%)
[Gate 3] Document Recall@5: >= 80%                   --> PASS (Đạt 88.82%)
[Gate 4] Evidence Recall Multi-hop Delta: >= +15%    --> FAIL (Đạt 0.0%)
[Gate 5] Zero Policy Attribution Bleed: 0 cases      --> FAIL (Có 1 case: trap_01)
[Gate 6] Zero Runtime Lexical Fallback: 0 fallbacks  --> PASS (Đạt 0)
```

### 3.3. Phân tích nguyên nhân gốc rễ (Root Cause Analysis) cho các Gate chưa đạt:

1. **Gate 2 (OOD Rejection = 0% thay vì 100%):**
   - *Nguyên nhân:* Trước đây đạt 100% là do từ điển `UNSUPPORTED_OUT_OF_DOMAIN_VOCAB` chặn sớm bằng từ khóa (ví dụ câu hỏi có từ "xe hơi", "thú cưng", "thưởng Tết" bị trả về rỗng ngay). Khi bỏ blacklist từ khóa theo yêu cầu kiến trúc, mô hình E5 embedding ánh xạ các câu hỏi OOD về không gian vector của các chính sách chung trong công ty với độ tương đồng cosine dao động từ 0.65 – 0.72. Trong không gian thuần ngữ nghĩa, cosine similarity chỉ chứng minh độ tương đồng tương đối, không chứng minh câu hỏi có được tài liệu hỗ trợ.
   - *Khuyến nghị:* Không được đưa blacklist từ khóa trở lại. Cần xử lý ở tầng LLM Response Verification: LLM kiểm tra xem câu hỏi có căn cứ trong bằng chứng được cung cấp hay không trước khi phát sinh câu trả lời.
2. **Gate 1 & Gate 4 (Multihop Resolution & Delta Evidence Recall):**
   - *Nguyên nhân:* Trong đồ thị Neo4j hiện tại (Schema v3, revision 17), các tài liệu chính sách rời rạc (ví dụ: Season Ticket Loan vs Cycle to Work vs Flexible Working) không có các cạnh liên kết thực tế (inter-document edges) kết nối giữa các Entity của các chính sách khác nhau. Theo quy tắc kiến trúc, chúng ta bị cấm sửa đổi node, fact, thêm cạnh hoặc re-ingest đồ thị. Khi không có cạnh nối giữa các tài liệu trong đồ thị, BFS với business depth tối đa là 2 chỉ có thể duyệt các node cùng tài liệu hoặc các node chia sẻ Entity nội bộ, do đó không thể mở rộng sang tài liệu thứ hai ngoài các Entity đã được Semantic Embedding tìm ra ở bước seed.
3. **Gate 5 (Policy Bleed = 1 case thay vì 0):**
   - *Nguyên nhân:* Case `trap_01` ("Who approves Season Ticket Loan: Facilities Team or People Team?") hỏi về cả hai team. Khi bỏ bộ lọc hardcode theo chuỗi con tên file, retrieval ngữ nghĩa tự nhiên lấy bằng chứng chứa cả hai thực thể này từ các hướng dẫn nội bộ liên quan.

---

## 4. Xác minh tính toàn vẹn cơ sở dữ liệu Neo4j

Đã thực hiện trích xuất và tính toán mã băm độc lập trước và sau toàn bộ quá trình sửa đổi code và chạy benchmark:
- **Tập tin ghi nhận:** `data/artifacts_embedding_bfs_fix_20261103/graph_integrity.json`
- **Pre-change Hash:** `0dcc99a4709968a2d9366bfd0aa2a83c8a1914cdc018a2041f635afe15e221f6`
- **Post-change Hash:** `0dcc99a4709968a2d9366bfd0aa2a83c8a1914cdc018a2041f635afe15e221f6`
- **So khớp:** `True` (100% khớp tuyệt đối)
- **Số lượng Node:** 6,736 | **Số lượng Edge:** 6,931 | **Revision:** 17 | **Generation:** `0444f6d3edca4be4bc65704191c023bb`
- **Kết luận:** Cơ sở dữ liệu đồ thị Neo4j chính không bị thay đổi bất kỳ node, cạnh, thuộc tính hay alias nào.

---

## 5. Danh mục tập tin bàn giao trong Artifact Folder

Thư mục lưu trữ: `data/artifacts_embedding_bfs_fix_20261103/`
1. `issue_closure.md`: Bảng đối chiếu chi tiết 8 vấn đề Codex và 15 verification points.
2. `implementation_map.md`: Sơ đồ các thành phần đã bỏ, call sites đã chuyển và utilities giữ lại.
3. `graph_before_metadata.json`: Metadata đồ thị trước khi thay đổi.
4. `graph_after_metadata.json`: Metadata đồ thị sau khi hoàn tất.
5. `graph_integrity.json`: Báo cáo đối chiếu băm SHA-256 xác minh tính toàn vẹn của Neo4j.
6. `codex_probes_postfix.json`: Kết quả thực thi 5 probe độc lập của Codex.
7. `cases_frozen.json`: Bản sao 100 ca kiểm thử đóng băng dùng cho benchmark.
8. `benchmark_B_C.json`: Kết quả chạy benchmark đầy đủ giữa Strategy B và Strategy C.
9. `traversal_trace.jsonl`: Toàn bộ trace chi tiết của các bước duyệt đồ thị BFS trên 100 câu hỏi.
10. `report.md`: Báo cáo tổng thể này.
11. `backups/`: Thư mục chứa các tệp mã nguồn nguyên bản trước khi chỉnh sửa để phục vụ rollback an toàn.
