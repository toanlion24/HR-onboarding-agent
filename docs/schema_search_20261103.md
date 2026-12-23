# Search theo schema hiện tại — 03/11/2026

Giữ nguyên graph, corpus, schema v3 và .env. Không ingest/re-index và không gọi model. Sửa search, sàng lọc nguồn, fallback và kiểm thử; không tự bật BFS production.

## Luồng sau sửa

```text
Câu hỏi / requirement
  → GraphSearch liên kết Entity và Document trong catalog
  → Lấy Fact qua SUBJECT_OF / OBJECT và kiểm provenance
  → Kiểm policy của từng Fact
  → BFS mở rộng bằng Entity ID khi thiếu bằng chứng
  → Dựng context nguyên văn, đánh citation và kiểm coverage cuối
  → Model nhận context; fallback chỉ dùng bằng chứng đúng facet
```

Schema giữ nguyên:

```text
Document --CONTAINS--> Chunk --SUPPORTS--> Fact
Entity --SUBJECT_OF--> Fact --OBJECT--> Entity
```

Một business step tương ứng Entity–Fact–Entity, hai cạnh vật lý. Document/Chunk phục vụ provenance, không dùng chung tài liệu để suy ra quan hệ nghiệp vụ.

## Những điểm đã sửa

- `policy_support.py` dùng tên/alias hiện có, nội dung và nguồn để phân biệt policy. Có approval/amount không đủ để nhận Fact của policy khác. Bỏ ngoại lệ evidence ngắn được tự chấp nhận.
- Điều kiện Season Ticket Loan và người duyệt Cycle to Work không được ghép thành coverage đủ. Role/MANAGED_BY không tự chứng minh thẩm quyền duyệt.
- Chỉ Fact liên quan mới tạo frontier; document_passage, Value và hub chung không tự làm cầu nối. Trace lưu parent chain và full stable Fact key.
- Giữ context cùng policy và điều kiện nguyên văn. Fact hỗ trợ chưa trả lời trực tiếp vẫn có thể vào context; coverage là heuristic, không phải semantic verification. Fallback không lấy điều kiện vay để lấp câu hỏi ai duyệt.
- Deadline BFS lấy min(request deadline, start + max_elapsed_ms). Retry dùng lại budget. Remaining timeout được truyền vào adapter adjacency/read transaction; bounded read không tự retry managed transaction.
- Kiểm generation trước/sau traversal; thay đổi generation thì loại bằng chứng đã tích lũy. Cache gắn scope, generation, date, status, Entity ID và fetch limit thực tế.
- Ứng viên bị loại vẫn tính candidate budget; fetch limit không vượt phần ngân sách còn lại. Truncation được báo rõ.

## Kiểm thử

Test mới tại `tests/test_graph_search_contract.py` kiểm tra policy/facet, passage, cache thật, timeout, nguồn snapshot và context/citation cuối. Fixture cơ học BFS cũ được sửa để liên quan requirement; không giữ ngoại lệ production vì test synthetic.

Suite cuối: **193 passed, 50 skipped, 0 failed**, tăng 20 test pass so với trước lượt sửa. Có 13 warnings của dependency và 29 subtests pass.

Integration tại `tests/test_graph_bfs_integration.py` dùng scope UUID và expected nonempty Fact IDs. Kiểm status/review_status, ngày hiệu lực, version, scope, limit và hướng đọc. Chỉ chạy trên đích test được cấu hình riêng bằng:

```text
NEO4J_BFS_TEST_URI
NEO4J_BFS_TEST_USER
NEO4J_BFS_TEST_PASSWORD
NEO4J_BFS_TEST_DATABASE
```

Thiếu cấu hình thì skip; đã cấu hình nhưng lỗi thì fail. Không đoán cổng 7687 hoặc Entity ID production. Fixture chỉ tạo/xóa hai scope UUID thuộc test trên đích đã chỉ định. Chưa chạy live integration vì Docker engine hiện không hoạt động.

```powershell
python -m pytest tests -q
python scripts/check_schema_search.py --output data/graph_optimization/schema_search_new_run
```

Lệnh benchmark yêu cầu thư mục output mới. Adapter snapshot dùng trực tiếp Python ranking/linking của GraphSearch, kiểm Document/Chunk/Fact và provenance. Nó vẫn mô phỏng fixed queries, không thay thế live Cypher tests.

## Kết quả offline

Chạy 60 câu bằng câu hỏi gốc, bỏ frozen_plan chứa đáp án: 120 lượt component retrieval, không gọi model. Đây là development đã được xem, không phải holdout mới hay service end-to-end.

| Chỉ số | Baseline | Candidate |
|---|---:|---:|
| Case positive gold | 58 | 58 |
| Case đủ nhóm evidence trong context | 45/58 | 44/58 |
| Mean evidence-group recall | 81,03% | 79,31% |
| Case citation registry sai | 0 | 0 |
| Case evidence lệch snapshot | 0 | 0 |
| Adjacency calls | 0 | 83 |
| Case có path depth≥2 với Fact còn trong context | 0 | 20 |

Hai case gold rỗng có recall=null, cần review unknown riêng. Không dùng proxy source_doc để tuyên bố semantic precision. 20 case chỉ xác nhận có mở rộng và giữ bằng chứng, chưa chứng minh 20 chuỗi suy luận đúng.

Ca mất nguồn là vi_08: “Nếu nghỉ trên 2 tuần thì nhân viên phải báo trước bao lâu?”. Câu hỏi không nêu loại nghỉ; filter không có anchor đủ chắc. Baseline qua expansion lấy được đoạn nghỉ phép. Đây là giới hạn linking/hiểu ngữ cảnh, chưa phải bằng chứng graph thiếu Fact. Cần kiểm tra resolver khi có lịch sử hoặc hỏi rõ loại nghỉ.

Vì recall chưa tăng và chưa có live integration/model answer review, không tuyên bố GO production. Bản sửa có regression test về độ đúng nhưng chưa chứng minh BFS tốt hơn tổng thể. Deadline transaction cũng không bao trùm toàn bộ thời gian kết nối/planner/generation.

## Artifact

- `data/graph_optimization/schema_search_20261103/validated/summary.json`: số liệu runtime cuối.
- `.../validated/results.json`: context, evidence, citation và trace từng lượt.
- `.../completed_tests.log`: kết quả suite cuối.
- `.../verification.json`: hash code và xác nhận file snapshot không đổi.
- `.../review.md`: review thay đổi và giới hạn còn mở.

Các output trước validated giữ làm lịch sử phát triển. Một bản thử lọc quá chặt từng làm mất context và giảm recall; đã sửa để tách context cùng policy với bằng chứng trực tiếp cho fallback.

## Cập nhật khi Neo4j được bật

Đã chạy integration trên container test riêng: suite cuối **204 passed, 46 skipped**. 30 lượt retrieval live hoàn tất; graph chính giữ nguyên full-content hash. Đã sửa timeout ClientError thành GraphUnavailable và bổ sung clarification loại nghỉ, có kiểm tra lịch sử trên dữ liệu thật.

Sau đợt rate limit và resume, đã thu đủ 15 cặp/30 phản hồi. Vòng đầu có 3 FAIL, đã sửa citation gate và ranking đúng facet, rồi retest các đường chịu ảnh hưởng. Quan sát mới nhất: **28 PASS, 2 PARTIAL**; baseline 15 PASS, candidate 13 PASS/2 PARTIAL, nên vẫn giữ BFS tắt. Đây là kết quả các pha + targeted retest, không phải batch mới 30 câu trên cùng phiên bản cuối. App đã restart, health/chat HTTP đã kiểm tra; graph không đổi. Chi tiết tại `data/graph_optimization/live_schema_search_20261103/report.md`. Các mục NOT RUN phía trên là trạng thái lịch sử.
