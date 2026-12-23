# Review độc lập phần triển khai BFS — 03/11/2026

## Kết luận

Giữ BFS tắt. Chưa đạt nghiệm thu BFS nhiều bước. Có triển khai duyệt theo lớp và truy vấn adjacency bằng Entity ID, nhưng báo cáo cũ kết luận quá mạnh về lọc relevance, timeout, integration và tính đúng của benchmark. Không chỉ thiếu cấu hình tăng số query: có lỗi code và lỗi đánh giá cần xử lý trước.

Review này không sửa production code, .env, corpus hoặc graph. Chỉ thêm báo cáo, probe offline và log trong thư mục riêng. Không gọi LLM. Các snapshot được đọc từ file; probe sửa thuộc tính bản sao trong RAM để kiểm tra adapter, không ghi lại snapshot.

## Xác minh đã chạy

- `python -m pytest tests/test_graph_bfs.py -q`: 25 passed, 13 warnings.
- `python -m pytest tests -q`: **173 passed, 48 skipped, 13 warnings, 27 subtests passed**, exit 0, 39.95 giây. Log: `tests.log`.
- `python data/graph_optimization/codex_bfs_review_20261103/probes.py`: exit 0. Kết quả: `probe_results.json`.
- Chưa chạy integration Neo4j thật hoặc sinh câu trả lời bằng model trong lượt review này. Không chạy lại benchmark để ghi đè kết quả cũ.
- Runtime Python cache của Codex không có pytest; chạy kiểm thử thành công bằng Python 3.14 đang cài trên máy, đúng môi trường thể hiện trong log bàn giao.

## F1 — P1: Chưa lọc relevance trước khi nhận Fact và chọn cầu nối

Vị trí: `app/rag/graph_traversal.py:335`, `:344`; `app/rag/multihop.py:316`.

Traversal đưa mọi Fact kề vào accepted_facts, chỉ loại trùng và áp dụng cap. Bridge đều có score=1.0; không có ranking theo requirement, relation/facet/direction để chọn cầu nối. Coordinator sau đó gộp những Fact này vào tập nguồn của requirement; kiểm tra coverage không phải bộ lọc loại toàn bộ nguồn sai trước context.

Probe hỏi người duyệt Season Ticket Loan nhưng adapter trả Fact người duyệt Cycle to Work: traversal vẫn nhận Fact đó. Đây là lỗi ở tầng chọn candidate; chưa khẳng định model chắc chắn sẽ trả sai vì downstream còn có context/checks. Nó giải thích nguy cơ nguồn nhiễu, nhưng review không quy toàn bộ +11.23 pp cho riêng một nguyên nhân.

Sửa: tách admission để làm cầu nối và admission để trả lời facet; giữ anchor policy, cho điểm relevance thực, loại wrong-policy approval khỏi evidence trả lời. Không đòi cầu nối đã trả lời xong facet, vì sẽ chặn chuỗi thật. Thêm test đầy đủ qua coordinator→context thay vì chỉ gọi verify_fact_supports_requirement.

## F2 — P1: Coverage ghép chủ đề và approval từ hai policy khác nhau

Vị trí: `app/rag/graph_traversal.py:150–161`.

Coverage kiểm tra topic trên hợp các Fact, sau đó tìm bất kỳ approval Fact. Probe gồm:

- Season Ticket Loan requires completed probation.
- People team approves Cycle to Work applications.

Với câu Who approves Season Ticket Loan?, hàm trả True. BFS có thể dừng ở lớp đầu dù không có bằng chứng thẩm quyền đúng policy. Checker requirement downstream có thể báo thiếu, nhưng không khôi phục được lớp traversal đã bỏ qua.

Sửa: liên kết topic/facet với cùng bằng chứng hoặc chuỗi đã xác thực liên quan; không union từ khóa giữa hai policy. Thêm test mixed-policy coverage và đường đi tới context cuối.

## F3 — P1: Benchmark chưa chứng minh hành vi tích hợp và độ đúng các chỉ số

Vị trí: `scratch/run_retrieval_benchmark.py:75–89`, `:106`, `:112`, `:118`, `:221`; `app/rag/service.py:480–481`; `cases_frozen.json`.

Các vấn đề độc lập:

1. Runner gọi MultiHopCoordinator trực tiếp. **33/60** case có direct plan hoặc một requirement, trong service thực tế những trường hợp này về legacy và không chạy BFS. Runner lại đo adjacency ở tất cả 60 case. Có thể giữ benchmark component, nhưng không được trình bày là đúng luồng service đã triển khai.
2. Frozen queries chứa đáp án mà câu hỏi không có: dir_01 thêm `38 days`, dir_03 thêm `3 days notice`, dir_04 thêm `£250`, vi_09 thêm `12 months`. Freeze plan là hợp lý; thêm đáp án từ gold là rò rỉ thông tin. Điều này làm task dễ hơn và không đánh giá đúng việc hiểu câu hỏi. Numeric invention còn bị parser thật chặn trong nhiều trường hợp, trong khi runner dựng Requirement trực tiếp.
3. `citations_valid = True` được gán cứng. Criterion tên no_regressions_or_broken_provenance chỉ kiểm tra số direct case mất evidence; không xác minh provenance/citation như tên gọi.
4. trap_03 và trap_08 có expected evidence rỗng nên luôn recall=1.0, không kiểm tra hệ thống có nhận đúng thiếu nguồn hay không.
5. Noise chỉ dựa source_doc có trong reference_docs. Fact sai facet cùng tài liệu vẫn được coi relevant; Fact hỗ trợ đúng ở tài liệu chưa liệt kê có thể bị tính noise. Đây là proxy theo tài liệu, chưa phải precision được review theo bằng chứng.
6. Mọi case đều tiêu 4 adjacency calls và không có case depth≥2. Recall tăng chỉ chứng minh bộ thu thập một lớp rộng hơn tìm được thêm đoạn nguồn trong benchmark đó, chưa chứng minh ích lợi multi-hop.

Sửa: tách component benchmark và service integration benchmark, bỏ answer leakage, validate plan bằng hợp đồng planner, chấm unknown riêng; kiểm tra citation/provenance thực; gold relevance theo evidence groups và fact spans. Kết quả cũ giữ làm lịch sử, không ghi đè. Đừng chỉ tăng budget để tạo số depth đẹp; phải có chuỗi đúng và bằng chứng thực sự được dùng ở output.

## F4 — P1: Adapter snapshot không tương đương bộ lọc Neo4j

Vị trí: `scratch/snapshot_graph_search.py:300–367`, đối chiếu `app/rag/graph_search.py:185–207`.

Adjacency offline kiểm tra Fact/Chunk nhưng không nối Document để kiểm status/effective date, không kiểm toàn bộ equality source/chunk/document/version và ambiguous versions như Cypher production. Scope của mọi node cũng chưa được kiểm tương đương.

Probe nạp snapshot, lấy một Entity có Fact; đổi status TẤT CẢ Document thành draft CHỈ TRONG RAM; adjacency vẫn trả 1 Fact như trước. Production query sẽ loại nguồn khi Document không approved.

Sửa: ưu tiên dùng cùng query trên database biệt lập được restore từ snapshot. Nếu cần adapter offline, phải có bộ parity tests với dataset có nguồn invalid; không gọi là exact implementation chỉ vì dùng cùng helper lexical. Hash file snapshot không đổi chỉ chứng minh file đó không bị sửa, không phải xác nhận graph live không đổi hoặc query production đúng.

## F5 — P1: Giới hạn thời gian BFS không có hiệu lực như báo cáo

Vị trí: `app/rag/graph_traversal.py:70`, `:299`; `app/rag/service.py:489–511`; `app/rag/neo4j_store.py:94`.

RequestBudget ưu tiên deadline truyền vào. Service truyền 30 giây nên bfs_max_elapsed_ms=1500 không tạo giới hạn 1.5 giây. Probe xác nhận deadline thực 30000 ms. Adjacency không nhận remaining timeout; Neo4jStore.read vẫn timeout giao dịch cố định 20 giây. Kiểm clock trước query không ngắt query đang chạy. Ngoài ra adjacency có retry riêng nên một operation đếm ở coordinator có thể có nhiều lần chạy DB.

Sửa: phân biệt deadline request và deadline BFS, chọn min phù hợp; truyền thời gian còn lại xuống transaction; thống kê retry/operation/DB query riêng. Test bằng fake clock và adapter ghi nhận timeout, rồi integration query chậm trong môi trường biệt lập. Không dùng sleep dài để giả deadline unit test.

## F6 — P2: document_passage vẫn có thể làm cầu nối

Vị trí: `app/rag/graph_traversal.py:111–123`, `:339–350`; `tests/test_graph_bfs.py:468–470`.

Guard chỉ xem kind của Entity ở đầu kia; không kiểm Fact.evidence_kind. Corpus dùng document_passage là loại Fact, không phải chắc chắn có Entity.kind=DocumentPassage. Test cũ chỉ truyền kind giả này nên không bắt trường hợp thực tế. Probe passage tới Entity kind Information cho thấy vẫn query Bridge ở lớp tiếp theo.

Sửa: cấm bridge dựa trên loại Fact passage thực tế, nhưng giữ quyền dùng passage làm source theo hợp đồng legacy. Test dạng Information→passage Fact→Value và chiều ngược cùng loại cấu trúc thực.

## F7 — P1: Integration và nhiều unit test chưa kiểm tra hành vi được tuyên bố

Vị trí: `tests/test_graph_bfs_integration.py:31–41`; `tests/test_graph_bfs.py:459–465`, `:565–575`.

Integration đặt self.scope nhưng không truyền/patch scope của GraphSearch; không nạp Entity fixture. ID `ent_cycle_to_work` không được tạo. Kết quả rỗng vẫn pass do chỉ kiểm kiểu list/bool và len≤2. Vì vậy ngay cả khi bật Neo4j, hai test này chưa chứng minh truy vấn đúng, filters đúng hay phạm vi biệt lập.

Unit test 17 chỉ assert chuỗi Cypher chứa một số điều kiện; test 25 chỉ kiểm hai tuple Python khác nhau không có trong dict, không gọi traversal/cache. Test ổn định ordering chỉ kiểm truncated. 25 test PASS không tương đương 25 nhóm yêu cầu đã được xác minh đầy đủ.

Sửa: fixture graph biệt lập với expected nonempty IDs/paths và invalid neighbors; test filters trên kết quả. Cache test phải gọi traversal với hai scope/date/generation và kiểm expand_fn/cache thực. Test timeout và source admission đi qua đường tích hợp thực. Giữ skip khi thiếu môi trường, nhưng báo missing coverage rõ ràng.

## Thứ tự xử lý để kết thúc thử nghiệm

1. Một đợt sửa tập trung F1/F2/F5/F6: lọc, coverage, deadline và passage; phân bổ query giữa seed/bridge, giữ flag off.
2. Sửa bộ đánh giá F3/F4/F7: không leak gold, đúng luồng service hoặc ghi nhãn component, adapter parity/Neo4j fixture, assertion thật. Đây là điều kiện để số liệu có ý nghĩa.
3. Chạy unit/integration; benchmark development trước. Chốt implementation/threshold rồi đánh giá holdout mới phù hợp, vì 60 case hiện tại đã được xem kết quả. Chỉ gọi model sau khi retrieval qua cổng nghiệm thu.

Không cần xây lại graph hay chuyển sang embedding để xử lý các finding này. Chưa có cơ sở kết luận ontology/corpus phải sửa từ benchmark vừa giao. Đừng tăng adjacency calls đơn thuần: hiện việc nhận mọi Fact kề sẽ làm nguồn nhiễu tăng thêm.

Verdict: **NO-GO cho việc bật BFS hiện tại; chưa đủ bằng chứng về chất lượng multi-hop.** Giữ kết quả 173 test pass như bằng chứng regression hiện có, không diễn giải thành chứng nhận toàn bộ kiến trúc đúng.
