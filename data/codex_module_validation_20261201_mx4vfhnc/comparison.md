# Đối chiếu từng ca với Anti

| ID | Anti | Codex | Quan sát của Codex |
| --- | --- | --- | --- |
| CFG-01 | PASS | PASS | Từ chối 3/3 giá trị sai. Biên score: [0.0, 1.0]. |
| CFG-02 | PASS | PASS | Đường dẫn tồn tại đúng=True. Đường dẫn thiếu fallback về data/search_indexes. |
| CFG-03 | PASS | FAIL | HTTP/status theo thứ tự khớp, thiếu, hỏng, lệch: [(200, 'healthy'), (200, 'degraded'), (200, 'degraded'), (200, 'degraded')]. Thiếu graph_ready, graph_generation và index_generation theo runbook. |
| CFG-04 | PASS | PASS | Lỗi Neo4j trước create KB: reached_ready, exception=(False, 'GraphUnavailable'); lỗi encoder=(False, 'RuntimeError'). |
| CFG-05 | PASS | PASS | Chưa commit/đã commit/Neo4j offline: [('rolled_back', 'old'), ('committed', 'new'), ('installing', 'new')]. |
| LOAD-01 | PASS | PASS | Markdown/TXT UTF-8 BOM đọc đúng, citation=['section Chính sách thử', 'section Điều kiện', 'section Ngoại lệ', 'document'] |
| LOAD-02 | PASS | PASS | {'.csv': ['row 1'], '.xls': ['sheet Alpha, row 2', 'sheet Beta, row 2'], '.xlsx': ['sheet Alpha, row 2', 'sheet Beta, row 2'], '.pdf': ['page 1', 'page 2']} |
| LOAD-03 | PASS | PASS | File rỗng và workbook hỏng bị từ chối: ['ValueError', 'BadZipFile'], không có package chờ duyệt. |
| LOAD-04 | PASS | PASS | Ưu tiên đường dẫn=['approved', 'draft'], từ chối 3/3 metadata sai. |
| LOAD-05 | PASS | PASS | 2 chunk; nguyên câu phủ định và ngoại lệ cùng xuất hiện trong ít nhất 1 chunk=True. |
| EXT-01 | PASS | PASS | Extraction không xuất bản evidence vắng mặt hoặc qualifier diễn giải. |
| EXT-02 | PASS | PASS | Kiểm tra cả label lạ và predicate trái ontology. |
| EXT-03 | PASS | PASS | Lỗi ontology: gọi 2 lần, feedback=True; lỗi hai lần: 2 lần và chuẩn bị passage. |
| EXT-04 | PASS | PASS | Payload từ 0 extracted facts chứa 1 passage fact; điều kiện được giữ=True. |
| EXT-05 | PASS | PASS | Số lần extraction theo source, lặp, đổi metadata, đổi content, model, schema: [1, 1, 2, 3, 4, 5]. |
| ING-01 | PASS | PASS | Tài liệu draft bị loại khỏi câu trả lời trong lần chạy tích hợp có phục hồi index. |
| ING-02 | PASS | FAIL | Job, trạng thái draft, revision qua hai lượt: [('failed', 'awaiting_approval', 1), ('failed', 'awaiting_approval', 2)]. |
| ING-03 | PASS | PASS | File khác hash: status=draft; approved_by trống=True. |
| ING-04 | PASS | PASS | Hai chế độ chạy trên Neo4j thử. |
| ING-05 | PASS | FAIL | Retry sau commit gọi publish lần thứ 2. |
| JOBS-01 | PASS | PASS | Transitions=queued, running, succeeded và progress={'completed': 1, 'total': 2}. |
| JOBS-02 | PASS | PASS | Một job running và ba job queued; job thứ năm ném MaintenanceBusy. |
| JOBS-03 | FAIL | FAIL | Slot giữ lại sau lỗi ghi queued: 1. |
| JOBS-04 | PASS | PASS | {'queued': 'interrupted', 'running': 'interrupted', 'succeeded': 'succeeded'} |
| STORE-01 | BLOCKED | PASS | Fault injection giữa publish giữ fingerprint và khả năng đọc. |
| STORE-02 | BLOCKED | PASS | Writer thứ hai dùng generation cũ bị từ chối, fingerprint giữ nguyên. |
| STORE-03 | BLOCKED | PASS | Ghi fixture ở scope riêng trên Neo4j clone và xác minh fingerprint cùng số node của scope gốc không đổi. |
| STORE-04 | PASS | PASS | Neo4j thử xác nhận không nhân bản và endpoint thiếu bị chặn. |
| STORE-05 | PASS | PASS | Kiểm tra refresh và invalidation qua Neo4j. |
| EMB-01 | PASS | PASS | Input encoder=['query: Điều kiện', 'query: Chi tiết', 'passage: Ngày bắt đầu', 'passage: Ngày kết thúc'], query=(2, 2), passage=(2, 2), empty=(0, 2) |
| EMB-02 | PASS | PASS | Vector queries=[[0.6000000238418579, 0.800000011920929], [0.0, 1.0]], dtype=float32, norm=[1.0, 1.0] |
| EMB-03 | PASS | PASS | Nguồn gold top-10 qua encoder thật và chỉ mục đóng băng, (rank, score)={'holiday_entitlement_en': (1, 0.848), 'holiday_entitlement_vi': (1, 0.7911)}. |
| EMB-04 | PASS | PASS | Hai worker dùng cùng encoder v1; tổng lượt load cả v1/v2=2. |
| IDX-01 | PASS | PASS | Ba biến thể NaN, checksum và shape cùng trường hợp model mismatch đều bị từ chối. |
| IDX-02 | PASS | PASS | Generation đổi trước publish bị từ chối. |
| IDX-03 | PASS | PASS | Lỗi ở staging không đưa build dở vào current pointer. |
| IDX-04 | PASS | FAIL | Rà tĩnh: export loại chunk có effective_from sau as_of, load_current chỉ xác thực generation và backend nên đổi ngày không tự kích hoạt rebuild. |
| IDX-05 | PASS | PASS | Records/vectors logic giống nhau=True; số đoạn encode sau hai lần 1/1; build ID khác. |
| SEARCH-01 | PASS | PASS | Kiểm tra Cypher và eligibility draft bằng Neo4j, còn biến thể ngày và retired cần probe riêng. |
| SEARCH-02 | PASS | PASS | Neo4j thật chỉ hydrate fixture hợp lệ, loại nguồn khác scope hoặc sai version; cache cũng được kiểm tra cô lập. |
| SEARCH-03 | PASS | PASS | EN, VI, tên tệp (HTTP, rank, path)=[(200, 1, 'neo4j_semantic_fact'), (200, 3, 'neo4j_bfs'), (200, 2, 'neo4j_bfs')]; ngoài phạm vi: Mình chưa tìm được bằng chứng phù hợp với câu hỏi này trong hệ thống. Bạn thử nêu rõ chủ đề hoặc tên chính sách, ví dụ: nghỉ phép, nghỉ ốm, Cycle to Work. Bạn cũng có thể hỏi ‘Trong tài liệu có những gì?’ để xem mục lục, hoặc liên hệ HR nếu cần xác nhận. |
| SEARCH-04 | PASS | PASS | Đo qua /api/graph/search trên Neo4j thật. 97/98 HTTP 200, 93 đúng nguồn và 87 khớp đầy đủ đoạn gold trong top 10. Cột quote là thước đo tự động. |
| BFS-01 | PASS | PASS | Giữ seed/đường ngắn và chống chu trình. |
| BFS-02 | PASS | PASS | Hai nhánh có lượt xét theo budget. |
| BFS-03 | PASS | PASS | Chế độ tắt BFS không gọi adjacency. |
| BFS-04 | PASS | PASS | Không trả kết quả lẫn generation. |
| BFS-05 | PASS | FAIL | Request 10 ms mất 51.9 ms; RetrievalUnavailable; builder được chạy ngay trong request. |
| BFS-06 | PASS | PASS | Kiểm kê số hàng, fact duy nhất và giới hạn theo tầng. Các biến thể deadline rebuild tính riêng. |
| PLAN-01 | PASS | PASS | Direct=1, compound=['pension', 'leave'], giữ nguyên hai query độc lập. |
| PLAN-02 | PASS | PASS | Planner lỗi hoặc unavailable đi theo fallback có giới hạn. |
| PLAN-03 | PASS | PASS | Câu hỏi Việt Nam không dùng policy UK. |
| PLAN-04 | PASS | PASS | Chuẩn hóa đồng nhất và giữ qualifier: ['xin nghi phep tren 10 ngay thi phai bao truoc bao lau', 'xin nghi phep tren 10 ngay thi phai bao truoc bao lau'] |
| DIALOG-01 | PASS | PASS | Follow-up giữ loại nghỉ từ lịch sử. |
| DIALOG-02 | PASS | PASS | Câu hỏi chuyển sang policy rõ ràng giữ nguyên chủ đề mới. |
| DIALOG-03 | PASS | FAIL | Action=None, phản hồi: Mình chưa tìm được bằng chứng phù hợp với câu hỏi này trong hệ thống. Bạn thử nêu rõ chủ đề hoặc tên chính sách, ví dụ: nghỉ phép, nghỉ ốm, Cycle to Work. Bạn cũng có thể hỏi ‘Trong tài liệu có những gì?’ để xem mục lục, hoặc liên hệ HR nếu cần xác nhận. |
| DIALOG-04 | PASS | FAIL | test_greeting_uses_model_and_no_graph_or_policy_citation_gate xác nhận chào hỏi gọi LLM một lần. Tiêu chí suite yêu cầu lượt social đơn giản không gọi LLM không cần thiết. |
| CTX-01 | PASS | PASS | Kiểm tra giữ nhiều facet và không phục vụ facet thiếu căn cứ. |
| CTX-02 | PASS | PASS | Citations khớp fact sau cắt context. |
| CTX-03 | PASS | PASS | Budget, dedup và giữ điều kiện. |
| CTX-04 | PASS | FAIL | DMS có retrieval score cao hơn nhưng fallback chọn []. |
| GEN-01 | FAIL | FAIL | Model giả lập: Employees can claim up to £360 per month for counselling [1]. Guard=[]. Output cuối: Employees can claim up to £360 per month for counselling [1]. |
| GEN-02 | PASS | FAIL | Khẳng định đảo ý phủ định lọt qua service: Probationary staff are eligible for counselling [1]. |
| GEN-03 | PASS | PASS | Không có evidence phù hợp thì không sinh quyền lợi. |
| GEN-04 | PASS | FAIL | Cặp pension_provider_en/vi giữ đúng Scottish Widows nhưng cả hai trả lời bằng tiếng Việt; vế tiếng Anh lệch kỳ vọng. |
| GEN-05 | BLOCKED | FAIL | Hai câu counselling phủ nhận hoặc bỏ qua quyền tự chọn therapist. Câu booking VI từ chối nhầm; nguồn yêu cầu HiBob. |
| LLM-01 | PASS | PASS | Primary thành công không failover, có provider metadata. |
| LLM-02 | PASS | PASS | Bao phủ 429, 5xx, timeout, 401 và cooldown. |
| LLM-03 | PASS | PASS | Phân loại lỗi, retry và không lộ nội dung nhạy cảm. |
| LLM-04 | PASS | PASS | Giới hạn admission và deadline xuyên provider. |
| HTTP-01 | FAIL | FAIL | Kiểm tra tĩnh các route quản trị; số dependency: {'/api/ingest': 0, '/api/upload': 0, '/api/jobs/{identity}/approve': 0, '/api/jobs/{identity}/source': 0}. Approved_by là input body. |
| HTTP-02 | PASS | PASS | [422, 422, 422, 422, 422, 200] |
| HTTP-03 | PASS | PASS | Mã lỗi phụ thuộc và lỗi nội bộ. |
| HTTP-04 | PASS | FAIL | Workflow test upload=202, trạng thái=awaiting_approval, download=200, preview/file khớp=True; route tải draft thiếu dependency xác thực. |
| UI-01 | PASS | PASS | Node regression 2 ca cho reload và hội thoại mới, chạy lại độc lập. |
| UI-02 | PASS | PASS | Hiện lỗi 503=true; input mở lại=true; trả lời sau retry=true. |
| UI-03 | PASS | PASS | Citation hiện nguồn=true; tiến độ 1/3=true; hiển thị hoàn tất=true. |
| UI-04 | PASS | NOT_RUN | Chưa có bằng chứng độc lập đủ điều kiện cho toàn bộ ca. |
| OPS-01 | BLOCKED | PASS | Build image mới, boot qua snapshot được clone. Health=healthy, chat=200. |
| OPS-02 | BLOCKED | NOT_RUN | Chưa chạy đủ ba biến thể restart thật. |
| OPS-03 | BLOCKED | NOT_RUN | Có percentile của /api/graph/search. Chưa đo đủ cold và warm chat theo tải cố định. |
| OPS-04 | BLOCKED | FAIL | Đối chiếu runbook với API thử: readiness payload khác tài liệu và runbook ghi endpoint upload /api/documents/upload, trong khi router đăng ký /api/upload. |
| EVAL-01 | PASS | FAIL | Collector khai báo judge_model từ settings ngay cả khi mode mặc định collect_for_codex và verdict=null. |
| EVAL-02 | PASS | PASS | Regression xác nhận citation hợp lệ nhưng evidence không liên quan bị chấm thiếu căn cứ. |
| EVAL-03 | BLOCKED | PASS | Thu 113/113 phản hồi; đối chiếu gold 113/113. Lượt đầu 90, retry tuần tự đủ 113. |
| EVAL-04 | BLOCKED | PASS | Chấm 15 ca unsupported trong bộ gốc và 12 paraphrase đã đóng băng, trong đó 7/8 supported đúng và 4/4 ngoài phạm vi xử lý phù hợp. |
| EVAL-05 | BLOCKED | PASS | So 4 ID với baseline theo cùng fixtures, graph, runtime và config. Cả hai lượt đúng 4/4 theo gold, Gemini là provider ở cả 4 cặp. |
