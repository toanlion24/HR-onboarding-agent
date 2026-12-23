# Review các sửa mới nhất của Anti — 03/11/2026

Phạm vi: graph_retrieval.py, graph_search.py, models.py, chat_routes.py và conversation.py được sửa khoảng 22:38–22:42. Không sửa runtime trong lượt review này. Có build lại image và kiểm tra ứng dụng để xử lý yêu cầu trước đó về cổng 8060; không ingest hoặc sửa dữ liệu graph.

## Kết quả

Trang chủ http://127.0.0.1:8060/ và /api/health đều trả **HTTP 200**. Health báo Neo4j primary revision 17, semantic index ready. Đây là xác nhận truy cập/startup, không phải kết luận câu trả lời đã đạt nghiệm thu.

Nhóm test liên quan: **55 passed**, 13 warnings, 7,31 giây. Log: data/codex_latest_anti_review_tests.log. Không chạy lại bộ benchmark hoặc gọi API LLM trong lượt này.

## 1. [P1] Vector reuse làm mất các window khác của cùng một Fact

Vị trí: `app/rag/graph_retrieval.py:533–545`.

Hướng tối ưu dùng lại vector đã build thay vì encode lại mọi Fact BFS là hợp lý. `graph_id` mới cũng giúp map numeric ID của Fact về index hiện tại. Tuy nhiên dictionary `fact_id_to_vec[rec.identity] = ...` ghi đè mỗi lần gặp window cùng identity. Kết quả chỉ còn vector window cuối, không phải window phù hợp với requirement.

Probe độc lập, cùng Fact BC có hai window vector chuẩn hóa: một phù hợp query, một không phù hợp. Không đổi graph/query/vector, chỉ đổi thứ tự hai window:

- Window liên quan đứng đầu → BC bị loại, chỉ còn AB.
- Window liên quan đứng cuối → BC được chọn cùng AB.

Đây là lỗi phụ thuộc thứ tự lưu trữ, có thể làm mất Fact dài và điều kiện quan trọng. Cần giữ list vector/row-index cho mỗi Fact, tính relevance theo từng requirement trên các window và dùng kết quả phù hợp; rehydrate vẫn lấy full evidence/Chunk. Regression bắt buộc đảo thứ tự window mà không đổi quyết định retrieval.

Lookup dùng text evidence làm key tiếp theo cũng không nên thay thế Fact/version/window identity: hai Fact cùng quote nhưng policy context khác có thể bị ghi đè vector khác nhau.

Probe: scratch/review_latest_anti_20261103.py.
Kết quả: data/codex_latest_anti_window_probe.json.

## 2. [P2] Thêm field trace vào GraphFact nhưng chưa điền khi trả response

Vị trí: `app/rag/models.py:51–54`; `app/rag/graph_retrieval.py:455–460,570–575,615–636`.

parent_fact_keys và requirement_ids được lưu trong RetrievedEvidence, còn GraphFact trả ra chỉ giữ các giá trị mặc định rỗng của hai field mới. `final_facts = [ev.fact ...]` không copy bindings sang GraphFact hoặc xuất riêng evidence trace tương đương.

Vì service serialize GraphFact, response/collection vẫn không có parent chain và requirement bindings đúng để kiểm tra BFS/citation theo từng ý. Cần xuất bindings khi chọn evidence cuối, hoặc trả schema trace riêng gắn stable Fact identity và tất cả đường hỗ trợ. Không chỉ thêm field vào model. Test phải kiểm tra response serialized, không chỉ cấu trúc nội bộ.

## 3. Những issue cũ vẫn mở, không phải lỗi mới phát hiện

Đã chạy lại probe trên code mới:

- **Deadline scoring**: timeout 10 ms, passage scoring dùng virtual clock 2.000 ms; coordinator vẫn trả evidence với stop_reason=max_depth. Reuse vector giúp giảm lượng encode, chưa thực thi budget cho cache misses, query encoding và ranking.
- **Coordinator cũ**: bật multihop_enabled và plan hai requirements vẫn chạm MultiHopCoordinator cũ; unified answer không được gọi. Bản sửa mới không thay service.py để đóng route này.
- **Admission**: Fact semantic_entity vẫn hưởng điểm seed và được miễn relevance filter của BFS. Chưa có kiểm chứng mới rằng nguồn nhiễu unknown đã được kiểm soát.

Kết quả probe: data/codex_latest_anti_remaining_probes.json. Không dùng p95 benchmark trước sửa vector cache để mô tả độ trễ bản mới: chưa benchmark lại bản này.

## 4. [P2] Thêm routing ngày/giờ nhưng chưa cấp thời gian hiện tại cho model

Vị trí: `app/rag/conversation.py:91–92`; `app/rag/service.py:446–451,617–622`.

Hỏi ngày/giờ đã được chuyển sang conversation thay vì graph, phù hợp về routing. Tuy nhiên conversation prompt chỉ gồm hướng dẫn tĩnh, history và câu hỏi; không có thời gian máy chủ hoặc timezone. Model không có nguồn để biết chính xác hôm nay/thứ mấy/mấy giờ. Nên xử lý bằng clock/timezone của ứng dụng hoặc cung cấp giá trị runtime đáng tin cậy. Không suy từ ngày trong user history.

Các regex mở rộng capabilities vẫn dùng fullmatch và không chứa đáp án chính sách; chưa phát hiện lỗi chặn câu HR cụ thể trong nhóm test đã chạy. CONCEPTS và dictionary cũ đã xóa trước đó không bị đưa trở lại.

## Thứ tự xử lý ngắn

1. Sửa window lookup và xuất binding trace đúng.
2. Đóng deadline/admission/coordinator còn mở, không thêm ngoại lệ từ khóa.
3. Kiểm tra ngày/giờ bằng nguồn runtime nếu giữ tính năng mới.
4. Sau đó mới đo lại B/C trên cùng phiên bản/hash. Không sửa graph để giải quyết các lỗi code này.

Kết luận: app đã hoạt động và hướng tái sử dụng vector đúng mục đích, nhưng **chưa xác nhận GO chất lượng retrieval**. Không cần review lại toàn bộ graph hoặc chạy nhiều lượt LLM để kiểm tra các lỗi deterministic phía trên.
