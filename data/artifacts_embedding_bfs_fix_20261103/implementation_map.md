# Sơ đồ triển khai và dọn dẹp kiến trúc Retrieval
**Phiên bản:** Embedding + Bounded BFS (Semantic Sole Entry & Graph Expansion)  
**Ngày cập nhật:** 03/11/2026

---

## 1. Thành phần cũ đã loại bỏ khỏi Runtime Retrieval

| Thành phần đã loại bỏ | Vị trí cũ | Lý do loại bỏ & Rủi ro đã triệt tiêu |
| :--- | :--- | :--- |
| `UNSUPPORTED_OUT_OF_DOMAIN_VOCAB` | `app/rag/graph_retrieval.py:69-84` | Từ điển blacklist hardcode các từ khóa (học phí, thú cưng, xe hơi, sao Hỏa...); gây lỗi chặn oan các câu hỏi kết hợp (compound) chứa ý hợp lệ như *"Explain the pension scheme and pet insurance."* |
| `is_unsupported_query` | `app/rag/graph_retrieval.py:87-92` | Heuristic early-return trước khi tra cứu dữ liệu; vi phạm nguyên tắc cơ chế admission tổng quát dựa trên evidence. |
| Hardcoded cross-policy filter (`has_season` / `has_cycle`) | `app/rag/graph_retrieval.py:550-562` | So khớp chuỗi con tên file ("season_ticket", "cycle_to_work") để lọc kết quả; loại bỏ triệt để và thay bằng tính điểm liên quan ngữ nghĩa (semantic relevance) thực tế. |
| Fixed BFS semantic score (`0.60`) | `app/rag/graph_retrieval.py:472, 486` | Thay bằng encode passage thực tế và tính cosine similarity với từng requirement vector; loại bỏ hoàn toàn việc gán điểm tĩnh. |
| Blind requirement binding | `app/rag/graph_retrieval.py:481` | Thay việc tự động gán toàn bộ `requirement_ids` bằng việc chỉ liên kết requirement có độ tương đồng đạt ngưỡng ($sim \ge 0.55$). |
| Reserved context slots for depth 2 | `app/rag/graph_retrieval.py:585-593` | Cơ chế ép dành tối đa 3 slot cho depth 2 dù điểm thấp; đã xóa bỏ để chỉ chọn bằng chứng có relevance cao nhất. |
| Lexical concept dependency in planner | `app/rag/retrieval_plan.py:81, 93` | Bỏ việc import và gọi `concepts()`, `BUSINESS_TOPICS`, `FOCUS_GROUPS`, `labels` trong `is_compound_question`; chuyển sang phân tích liên từ ngữ pháp thuần túy. |
| Unconditional admission of first context block | `app/rag/graph_retrieval.py:692` | Bỏ việc block đầu tiên tự động vượt qua giới hạn `max_chars`; nếu block 1 không vừa thì không nhận. |
| Biased benchmark synonyms | `scripts/run_benchmark_bc.py:54-65` | Xóa các ánh xạ sai lệch (`carry over -> hibob`, `clawback -> relocation`, `24/7 -> therapists`, `salary sacrifice -> net salary`). |
| Auto-winner evaluation heuristics | `scripts/run_answer_eval_bc.py:165-192` | Bỏ quy tắc tự chọn C thắng khi có depth 2 hoặc khi số fact C $\ge$ B. |

---

## 2. Bảng chuyển đổi Call Sites (Call Sites Migration)

| Điểm gọi (Call Site) | Cơ chế trước đây | Cơ chế hiện tại (Embedding + BFS) | Đảm bảo tương thích |
| :--- | :--- | :--- | :--- |
| `HRKnowledgeBase.answer()` | Rẽ nhánh phức tạp vào `_answer_multihop` hoặc `_legacy_graph_answer` | Định tuyến trực tiếp và thống nhất vào `_unified_graph_answer` | API chat giữ nguyên cấu trúc đầu ra (`answer`, `sources`, `retrieval`) |
| `GraphSearch.search()` | Facade gọi sang `MultiHopCoordinator` hoặc lexical | Gọi duy nhất `GraphRetrievalCoordinator.retrieve()` với single request budget | Tương thích chữ ký cũ: `(query, limit, status, as_of)` |
| `is_compound_question()` | Phân loại dựa trên tập từ vựng `concepts()` | Phân loại dựa trên cấu trúc liên từ câu (`và`, `and`, `đồng thời`, `versus`, dual interrogatives) | Không phụ thuộc từ điển nghiệp vụ |
| `Neo4jStore.state()` | Luôn dùng `settings.neo4j_scope` mặc định | Chấp nhận tham số `scope` truyền từ Coordinator | Đảm bảo multi-tenant và kiểm tra nhất quán snapshot đúng scope |
| `Neo4jStore.read()` | Timeout tối thiểu bị ép cứng lên 3.0s | Timeout được tính chính xác theo thời gian còn lại: `max(0.05, deadline - time.monotonic())` | Không làm trễ hoặc vượt quá deadline người dùng |

---

## 3. Các Utility giữ lại và lý do

| Utility | Vị trí | Lý do giữ lại (Không phải lexical search) |
| :--- | :--- | :--- |
| `phrase(text)` | `app/rag/graph_search.py` | Chuẩn hóa chuỗi (chuyển chữ thường, bỏ dấu thanh tiếng Việt) dùng để so khớp nhãn danh từ riêng, an toàn và có tính tất định. |
| `normalized(text)` | `app/rag/graph_schema.py` | Chuẩn hóa định dạng định danh node/entity theo schema đồ thị v3. |
| `stable_id(*args)` | `app/rag/graph_schema.py` | Hàm băm SHA-256 xác định danh tính duy nhất của Chunk, Entity, Fact. Phục vụ xác minh tính toàn vẹn, không liên quan đến lexical ranking. |
| `stable_fact_key(fact)` | `app/rag/citation_registry.py` | Khóa định danh composite của Fact dựa trên document, version, chunk, triple và evidence. Dùng làm `parent_fact_keys` và deduplication. |
| `is_valid_bridge_entity(eid, name, kind)` | `app/rag/graph_retrieval.py` | Guard ngăn chặn bùng nổ đồ thị (chặn node kiểu Value, Document, Chunk, và các đại từ nhân xưng như we/you/they). |
| `get_ambiguous_document_sources(tx, ...)` | `app/rag/semantic_linking.py` | Kiểm tra tính nhất quán phiên bản (Document/Chunk version consistency) trong Neo4j trước khi hydration. |

---

## 4. Xác nhận không còn đường Lexical Fallback trong Runtime

Chúng tôi khẳng định và cam kết các nguyên tắc kiến trúc sau:
1. **Embedding là đường tìm ứng viên duy nhất:** Cả Entity seeds và Fact candidates chỉ được truy xuất qua vector search trong sidecar semantic index (`IndexRegistry`).
2. **Không có Lexical Fallback khi lỗi:** Khi sidecar index bị thiếu, hỏng (`CorruptIndexError`), cũ (`StaleIndexError`), hoặc không tương thích encoder (`IncompatibleIndexError`), pipeline lập tức dừng và bắn ngoại lệ `RetrievalUnavailable`. Không có bất kỳ khối `try...except` nào chuyển hướng sang tìm kiếm từ khóa.
3. **Fail-Closed khi Neo4j mất trạng thái:** Khi trạng thái cơ sở dữ liệu Neo4j sau truy vấn (`Neo4jStore.state`) bị thay đổi generation hoặc không truy cập được, hệ thống bắn `GraphUnavailable` / `GraphConsistencyError`, hoàn toàn không trả về kết quả chưa được xác minh.
4. **Không có alias/keyword matching trong BFS expansion:** Quá trình mở rộng BFS trên Neo4j hoàn toàn dựa trên cấu trúc liên kết cạnh `(Entity)-[:SUBJECT_OF]->(Fact)-[:OBJECT]->(Entity)` của các node đã được hydrate từ semantic seeds.
