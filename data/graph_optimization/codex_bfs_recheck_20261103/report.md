# Đối chiếu đợt sửa BFS — 03/11/2026

## Kết luận

**Chưa chấp nhận verdict GO để bật BFS.** Có cải thiện ở phân bổ layer/query và dừng sớm khi có initial_facts, nhưng nhiều finding vòng trước vẫn tái hiện được. Không phải các yêu cầu mới phát sinh: đây là kiểm tra lại đúng F1–F7 của báo cáo trước.

Không thay đổi production code, graph, corpus hoặc .env trong lượt này. Không gọi LLM, không chạy lại benchmark để ghi đè artifact. Có probe đọc snapshot và sửa bản sao Document trong RAM, không ghi snapshot/database.

## Phần cải thiện đã xác nhận

- Code có thêm is_relevant_candidate_fact, initial_facts early exit, chia query budget theo số lớp còn lại và điểm bridge theo facet.
- Artifact mới ghi tổng adjacency 34 thay cho 240; có 7 case depth≥2 và có path depth 2 trong trace, không chỉ trường depth_reached.
- 7 case là chain_04, chain_08, chain_11, trap_01, trap_03, trap_05, trap_08. Chỉ **3** thuộc nhóm two_step_chain. Có đi sâu ở trap không tự chứng minh tìm đúng chuỗi bằng chứng cho câu hỏi nghiệp vụ.
- Noise theo proxy source_doc trong báo cáo là 10.54%, tăng 1.47 pp. Chưa xác nhận đây là tỷ lệ nguồn sai theo review ngữ nghĩa.

## Những điểm chưa được sửa xong

### 1. P1 — Source filter vẫn chấp nhận sai policy; còn nhánh bỏ lọc vì test synthetic

Vị trí `app/rag/graph_traversal.py:195–245`.

Filter dùng OR giữa topic/token/facet. Câu Who approves Season Ticket Loan? và Fact People team approves Cycle to Work applications. vẫn trả relevant=True qua nhánh approval. Việc cùng facet approval không đủ giữ chủ đề policy. Không thể ghi F1 đã đóng chỉ vì noise theo source_doc giảm.

Đặc biệt dòng 201 có `if len(fact.evidence.strip()) < 15: return True` với comment preserve synthetic unit tests. Probe evidence `Free coffee.` vẫn được nhận cho câu hỏi người duyệt khoản vay. Không đưa ngoại lệ cho test vào logic production; nên sửa fixture thành bằng chứng hợp lệ hoặc inject strategy test, rồi kiểm thử đúng admission contract.

Bridge collection ở dòng 419 nằm ngoài nhánh relevant: Fact bị loại vẫn có thể dẫn traversal sang Entity khác. Cần phân biệt admission cầu nối với admission trả lời, và có lý do liên quan rõ ràng cho cầu nối, thay vì mở qua mọi Fact bị loại.

### 2. P1 — Dừng sớm vẫn ghép bằng chứng của hai policy

Vị trí `app/rag/graph_traversal.py:137–164`.

Probe ghép (1) Season Ticket Loan requires completed probation. và (2) People team approves Cycle to Work applications. cho câu Who approves Season Ticket Loan? vẫn coverage=True. Ngưỡng overlap 0.6 không khắc phục được việc gom topic của Fact này với approval của Fact khác. Early exit mới khiến trường hợp này có thể không query adjacency ngay từ đầu.

Sửa đúng finding cũ: cùng policy và đúng facet phải được ràng buộc trong cùng source span hoặc chuỗi hỗ trợ hợp lệ. Không tăng lexical threshold đơn thuần. Test mixed-policy cần gọi cả checker và traversal initial_facts path.

### 3. P1 — Deadline 1,5 giây vẫn bị thay bởi 30 giây

Vị trí `app/rag/graph_traversal.py:70`, `:341–342`; `app/rag/multihop.py:183`; `app/rag/service.py:489–511`; `app/rag/neo4j_store.py:94`.

Probe coordinator có traversal max_elapsed_ms=1500 và deadline 30 giây vẫn cho effective deadline=30000 ms. Thêm kiểm tra còn ≤5ms chỉ kiểm tra deadline sai đang có; không tạo giới hạn BFS riêng và không ngắt query chạy lâu. Adapter adjacency chưa nhận remaining timeout, transaction read vẫn cố định 20 giây.

Cần min(request deadline, BFS deadline), truyền timeout còn lại vào transaction; kiểm thử bằng fake clock và timeout argument ghi nhận thực tế. F5 chưa đóng.

### 4. P1 — Các lỗi benchmark cũ vẫn còn

Vị trí `scratch/run_retrieval_benchmark.py:75–118`, `:221–226`; `cases_frozen.json`; `app/rag/service.py:480–481`.

- `citations_valid = True` vẫn gán cứng.
- Criterion no_regressions_or_broken_provenance vẫn chỉ kiểm số direct case mất expected evidence; không kiểm provenance.
- trap_03 và trap_08 vẫn có gold rỗng nên tự nhận recall=1.0 bất kể hành vi unknown có đúng không.
- Query `Work Ready allowance £250 budget` còn đưa đáp án vào retrieval dù câu hỏi hỏi ngân sách bao nhiêu. Các ví dụ answer leakage khác trong review trước vẫn còn.
- Runner gọi coordinator trực tiếp; **33/60** case direct hoặc một requirement sẽ bypass BFS trong service thật. Benchmark component cần được ghi nhãn và có service integration riêng.
- Noise vẫn dựa tài liệu có trong reference_docs, chưa gán nhãn relevance theo claim/evidence.
- Criterion depth≥2 chỉ đếm mọi case có depth, không kiểm đúng chuỗi/evidence và đóng góp vào context cuối. 7 case sâu không tương đương 7 case nghiệp vụ đã chứng minh lợi ích multi-hop.
- Kết quả cũ ở cùng thư mục đã bị ghi đè, trong khi kế hoạch yêu cầu giữ lịch sử. Review trước còn lưu vài số liệu, nhưng không thay thế được artifact đầy đủ phiên bản trước.

Vì các điểm này, số 100% recall và GO tự động không phải nghiệm thu đầy đủ. Freeze lại benchmark sau khi bỏ rò đáp án; giữ các kết quả development đã xem, không tiếp tục gọi cùng 30 holdout đã dùng để chỉnh thuật toán là tập chưa nhìn thấy.

### 5. P1 — Snapshot adapter vẫn không kiểm Document như Cypher production

Vị trí `scratch/snapshot_graph_search.py:315–382`.

Probe đổi TẤT CẢ Document.status thành draft trong RAM, adjacency vẫn trả Fact. Adapter chưa tương đương kiểm Document approved/effective_from và consistency source/version của query production. F4 vẫn tái hiện. File hash snapshot không đổi chỉ xác minh file không bị sửa, không chứng nhận query production hay graph live.

### 6. P2 — Passage vẫn mở đường tới lớp tiếp theo

Vị trí `app/rag/graph_traversal.py:419` và is_valid_bridge_entity.

Probe Fact.evidence_kind=document_passage nối tới Entity kind Information vẫn gọi tiếp Bridge. Chưa có guard dựa evidence_kind thực tế. Fact passage bị relevance filter loại cũng không ngăn nó tạo next frontier. F6 chưa đóng.

### 7. P1 — Integration vẫn có thể PASS rỗng và không tạo scope biệt lập

Vị trí `tests/test_graph_bfs_integration.py:18`, `:39–63`.

Đã thêm hai test nhưng không nạp fixture hoặc yêu cầu kết quả nonempty. self.scope chưa được truyền vào GraphSearch/settings. Test quarantine chỉ kiểm status, không review_status; vòng for trên [] không kiểm gì. Test effective date chỉ assert list. Socket probe hardcode 127.0.0.1:7687 có thể skip nhầm khi URI cấu hình dùng 7688; nó cũng không chứng minh Docker daemon không chạy.

Cần môi trường Neo4j thử nghiệm riêng, fixture seed có thật và expected fact/path IDs; assert exclude từng nguồn invalid. Thiếu môi trường thì giữ NOT RUN; không gọi việc thêm assert kiểu list là hoàn thành integration.

## Probe và kiểm thử

- Script: `probes.py`; output: `probe_results.json`. Chạy bằng Python trên máy, exit 0.
- Các lỗi tái hiện: wrong_policy_approval_still_relevant=True; mixed_policy_coverage_still_true=True; unrelated_short_evidence_accepted=True; passage queries=[Source, Bridge]; effective deadline=30000; snapshot trả Fact khi toàn bộ Document draft trong RAM.
- Chạy lại `python -m pytest tests -q`: **173 passed, 50 skipped, 13 warnings, 27 subtests passed**, exit 0, 35.83 giây; log riêng `tests.log`. Không dùng số test pass làm bằng chứng các probe lỗi đã hết.

## Điểm dừng và yêu cầu sửa cụ thể

Giữ flag tắt. Không cần thêm vòng review rộng hoặc thay ontology. Cần sửa đúng các lỗi đang mở, mỗi lỗi có regression test từ probe tái hiện trên, rồi mới chạy benchmark đã sửa. Điều kiện đóng issue là probe không còn tái hiện lỗi và test integration có assertion hành vi, không phải đổi nhãn trong code_review.md sang Resolved.

Chưa có live Neo4j integration hoặc model answer evaluation trong lượt review này. Verdict độc lập: **NO-GO cho production, thử nghiệm BFS có tiến bộ nhưng chưa được nghiệm thu**.
