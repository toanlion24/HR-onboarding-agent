# Review độc lập sau triển khai Embedding + BFS — 03/11/2026

## Kết luận

**NO-GO cho triển khai bản hiện tại.** Đã có coordinator semantic+BFS, hydration dùng chung filter và cơ chế báo index unavailable. Tuy nhiên chưa đạt yêu cầu bỏ ngoại lệ theo từ khóa, chưa có semantic ranking thật cho BFS, và bộ chấm đang tự suy ra chiến thắng thay vì kiểm tra nội dung. Có thêm lỗi dependency Docker và citation registry cần sửa trước khi restart/rebuild ứng dụng.

Review đọc code hiện tại và artifact Anti, chạy pytest trong `tests`, chạy probe độc lập bằng mock và kiểm tra dependency trong container đang chạy. Không sửa runtime code, Neo4j, corpus hay `.env`; không chạy lại bộ gọi LLM.

## 1. [P1] Bản Docker hiện tại không import được ứng dụng mới

Vị trí: `app/rag/graph_retrieval.py:29`; `app/rag/service.py:25`; `Dockerfile:9–10`; `requirements.txt`.

Service import coordinator trực tiếp; coordinator import NumPy ngay khi load module. Image chỉ cài requirements chính, không có NumPy/encoder. Kiểm tra container hiện tại: numpy=False, sentence_transformers=False, torch=False. Chạy process mới `import app.main` trong container thất bại **ModuleNotFoundError: No module named 'numpy'**.

Server cũ còn chạy không chứng minh bản code mới khởi động được: worker có thể vẫn giữ module cũ trong bộ nhớ. Không restart ứng dụng để thử khi chưa sửa dependency. Cần đưa dependency vào image/profile deployment đúng với pipeline bắt buộc semantic, mount/cache encoder và index, rồi kiểm tra import/startup/readiness của image mới.

## 2. [P1] OOD 100% được tạo bởi blacklist từ khóa, vi phạm yêu cầu kiến trúc

Vị trí: `app/rag/graph_retrieval.py:69–92,263–276,550–562`.

Thêm `UNSUPPORTED_OUT_OF_DOMAIN_VOCAB` gồm học phí, thú cưng, thuê nhà, xe công ty, visa, thưởng Tết, golf, sao Hỏa… Query khớp từ sẽ trả rỗng trước khi đọc graph/index. Sau retrieval còn chặn riêng hai file Season Ticket/Cycle theo substring của câu hỏi.

Probe: **“Explain the pension scheme and pet insurance.” bị chặn toàn bộ**, mất luôn ý pension có trong nguồn. OOD benchmark 100% không chứng minh semantic rejection tổng quát. Thay cách diễn đạt ngoài từ điển hoặc sau này thêm dữ liệu liên quan vẫn có thể sai.

Đây là chính cách vá theo case người dùng đã yêu cầu bỏ. Xóa blacklist và cặp policy guard hardcode; thay bằng evidence admission/identity binding tổng quát. Hiệu chỉnh trên development, giữ unknown và multi-intent controls. Không sửa graph để né vấn đề này.

## 3. [P1] BFS chưa được xếp hạng theo nghĩa; có lỗi dừng trước lớp cần thiết

Vị trí: `app/rag/graph_retrieval.py:472–486,504–506,564–593`.

- Mọi Fact BFS mới được gán `semantic_score=0.60` cố định, không encode/scoring evidence so với requirement. Ranking chỉ trừ depth penalty.
- Mọi Fact BFS được gắn **tất cả requirement IDs**, không kiểm tra nó hỗ trợ ý nào.
- `parent_fact_keys` lưu Entity ID thay vì Fact identity của đường đi; không có chuỗi Fact cha đúng nghĩa.
- Context dành sẵn tối đa ba slot cho depth 2 để bảo đảm có bằng chứng depth 2, bất kể relevance. Điều này có thể làm trace “đẹp” nhưng tăng nguồn nhiễu.
- Sau hydrate, lớp BFS đầu có thể chỉ trả lại Fact đã biết nhưng khám phá được bridge mới. Code vẫn dừng vì `new_facts_in_layer == 0`, nên không dùng bridge đó đi tiếp.

Probe seed A, hydrate A→B, max_seed_entities=1; adjacency lớp 1 trả lại A→B. Kết quả dừng `no_new_admissible_evidence`, depth=1, chỉ gọi batch [A]; B không được mở rộng dù bridge B mới hợp lệ. Không có passage encode trong probe.

Cần relevance thật theo requirement, binding đúng, giữ parent chain và dừng dựa cả frontier mới. Không ép depth 2 vào context để vượt gate. Batch adjacency `ORDER BY row.id LIMIT` hiện cũng không bảo đảm quota mỗi Entity; hub có thể chiếm hết kết quả và hydration chưa chịu chung candidate cap.

## 4. [P1] Citation/source map chứa bằng chứng không có trong context cuối

Vị trí: `app/rag/graph_retrieval.py:648–696`.

Code gán citation, cập nhật map/sources trước khi kiểm tra chunk có vượt budget không. Khi block thứ hai bị loại, source và citation của block đó vẫn còn. `selected_facts` cũng không phản ánh chunk thực sự bị loại. Block đầu luôn được nhận ngay cả khi vượt max_chars.

Probe hai chunk, max_chars=1: context dài 270 ký tự, citation/source count=2, nhưng `[2]` không xuất hiện trong context. Đây là lỗi contract kiểm chứng nguồn, không chỉ lỗi trình bày.

Cần quyết định admission của block trước, sau đó đánh citation và trả chính xác tập Fact/source được đưa vào context. Có cơ chế rút gọn block lớn giữ điều kiện hoặc báo không đủ budget; không bỏ qua giới hạn block đầu.

## 5. [P1] Chấm câu trả lời và benchmark vẫn không đủ giá trị nghiệm thu

Vị trí: `scripts/run_answer_eval_bc.py:148–192`; `scripts/run_benchmark_bc.py:53–95,208–230`.

Collector tự cho C thắng multi-intent nếu có depth 2 **hoặc số Fact C >= B**. Với trap khác trap_01 thì tự chọn C. Với direct chỉ cần nhiều Fact bằng hoặc hơn B là “Slight edge”. Các điều kiện này không kiểm tra answer đúng/đủ/citation. Thậm chí rationale trap_01 khẳng định People Team phê duyệt Season Ticket Loan, trong khi nguồn Season Ticket Loan không nêu người duyệt.

Evidence metric vẫn ghép toàn bộ nguồn rồi tìm từ rời. Bổ sung `EVIDENCE_SYNONYMS` còn có ánh xạ không tương đương:

- carry over → HiBob;
- clawback → relocation/address change;
- 24/7 → therapists;
- salary sacrifice → net salary.

Probe chỉ có “Annual leave is booked in HiBob.” vẫn đạt **recall=1.0 cho carry over**. Không thể dùng để đánh giá quyền lợi/điều kiện. Precision hiện vẫn là đúng file, không phải Fact hỗ trợ câu hỏi. Benchmark decomposition còn dựa category gold và split chuỗi “và/and”, khác planner service thật.

Live artifact chỉ lưu source count, fact count và ba triple rút gọn; không đủ full source/context binding để chấm citation độc lập. Báo cáo “C thắng toàn diện 5/5 câu nhiều ý” là kết quả của rule tự chấm, chưa phải đánh giá nội dung.

Cần giữ raw responses đầy đủ, chấm từng claim/điều kiện/citation với evidence group được xác minh. Không suy ra thắng từ số Fact/depth. Baseline A cũ sử dụng gold/metric khác, không được dùng trực tiếp để kết luận mức tăng trên gold mới.

## 6. [P2] Consistency và deadline chưa fail closed

Vị trí: `app/rag/graph_retrieval.py:219–228,279,519–541`.

- Đọc state cuối lỗi bị warning rồi vẫn trả evidence. Probe state đầu hợp lệ, state cuối GraphUnavailable: vẫn trả một Fact. Không xác minh được generation thì chưa đủ cơ sở trả tập evidence đã thu.
- Transaction timeout bị nâng lên ít nhất 3 giây dù deadline có thể chỉ còn ít hơn; graph state đầu nâng tối thiểu 1 giây.
- Encoder warm-up xảy ra trước start timer, nên trace không đo cold-load; cần báo riêng và không gọi đây là total latency cold.
- Coordinator nhận scope riêng nhưng `Neo4jStore.state()` luôn đọc settings.neo4j_scope; state consistency của scope khác chưa được kiểm tra đúng.

Sửa budget theo thời gian còn lại; fail hoặc retry có giới hạn khi không kiểm tra được graph state. Dùng scope nhất quán trong mọi state read.

## 7. [P2] Chưa thực sự có một pipeline và chưa bỏ hết concept routing

Vị trí: `app/rag/service.py:435–437,606–729`; `app/rag/retrieval_plan.py:81,93`; `app/rag/graph_search.py:471–485`.

Khi multihop_enabled=true, service vẫn vào coordinator cũ; search_fn của nó lại gọi GraphSearch.search, vốn đã chạy coordinator semantic+BFS. Vì vậy tồn tại nguy cơ BFS lồng và budget riêng thay vì một chủ thể quản lý. Cờ mặc định multihop=false không thay thế việc sửa nhánh có thể cấu hình này.

`is_compound_question` vẫn dùng concepts để quyết định có gọi planner, nên tuyên bố “không còn concepts trong runtime” chưa đúng. GraphSearch.search và service còn tạo RetrievalConfig khác nhau; chưa có cùng một entry contract cho API search và chat.

Cần cả direct/multi-intent đi chung coordinator mới; requirements đi vào một request budget. Tách utility ra khỏi module search cũ, bỏ các nhánh obsolete thay vì để wrapper và code dead song song.

## 8. [P2] Báo cáo integration và rollback không khớp bằng chứng

- `integration.log` ghi **4 skipped**, chưa chạy fixture Neo4j biệt lập. Báo cáo lại gọi 65/65 là “unit/integration tests”; không đủ bằng chứng live semantic hydration/BFS đã được kiểm thử.
- Test tên `test_09_bfs_chain_depth_2` chỉ assert depth_reached >= 1. Test multi-intent bindings chỉ kiểm tra requirement IDs trong trace, không kiểm tra Fact binding. Do đó tests pass chưa bác bỏ các lỗi phía trên.
- Rollback hướng dẫn `git apply --reverse git_diff_before.patch` không phải snapshot sau-trước của lượt triển khai; nhiều module mới untracked không nằm trong git diff. Có nguy cơ đảo các thay đổi cũ của người dùng và không hoàn tác code mới.
- Graph before/after hash trong artifact Anti trùng nhau; đây là tín hiệu bảo toàn dữ liệu tốt. Lượt review không tự tạo lại snapshot toàn graph nên không tuyên bố tự xác minh toàn bộ hash hiện tại.

## Kiểm chứng độc lập và thứ tự đóng lỗi

Probe: `scratch/recheck_embedding_bfs_20261103.py`.
Kết quả: `data/codex_embedding_bfs_recheck_probes.json`.
Test log mới: `data/codex_embedding_bfs_recheck_tests.log`.

Kết quả chạy mới `python -m pytest tests -q --tb=short`: **240 passed, 50 skipped**, 29 subtests passed, 13 warnings trong 116.70 giây. Các probe độc lập vẫn tái hiện lỗi vì assertion hiện tại chưa kiểm tra những contract bị vi phạm. Không chạy integration sống mới trong lượt review và không tính skipped thành PASS.

Chỉ sửa ba nhóm trong cùng đợt:

1. **Runtime**: dependency Docker, một coordinator, consistency/deadline và context/citation admission.
2. **Search**: bỏ blacklist/cặp policy hardcode; semantic scoring BFS theo requirement, bridge/stop/budget/path đúng.
3. **Đánh giá**: bỏ auto-winner và synonyms sai; gold/metric/source bindings đúng, integration thật; sau đó chạy lại B/C trên phiên bản đã đóng băng.

Không cần xây lại graph. Chưa có cơ sở kết luận thiếu cạnh liên tài liệu là nguyên nhân chính khi chính BFS/search và bộ đo còn các lỗi tái hiện được ở trên. Không cần tiếp tục chạy nhiều vòng LLM trước khi đóng các lỗi deterministic này.
