# Implementation Map: Chuyển Đổi Sang Kiến Trúc Retrieval Embedding + Bounded BFS

**Dự án:** HR Graph Assistant  
**Ngày thực hiện:** 2026-11-03  
**Phạm vi:** Bỏ hoàn toàn lexical search khỏi runtime, chuyển sang pipeline duy nhất: Semantic Embedding (Entity + Fact) -> Neo4j Hydration/Verification -> Bounded BFS (max business depth 2) -> Semantic Ranking & Selection -> Sequential Citations -> LLM.

---

## 1. Thành Phần Cũ Đã Loại Bỏ Khỏi Runtime

| STT | Thành phần cũ | Trạng thái trong runtime mới | Cơ chế thay thế tương ứng |
|---|---|---|---|
| 1 | `match_strength` & alias matching để chọn seed | **ĐÃ BỎ** | Seed thu hoạch độc quyền từ candidate embedding (`SemanticIndex` Entity & Fact endpoints) |
| 2 | `CONCEPTS` & `TOPIC_PHRASES` | **ĐÃ BỎ** khỏi routing, retrieval và ranking | Semantic dense embedding (`intfloat/multilingual-e5-base`, dimension 768) |
| 3 | Token `@concept` trong query routing | **ĐÃ BỎ** | Decompose query đa ý qua `Requirement(id, query)` chuẩn hoá |
| 4 | `requested_topics` / `document_topics` / `routed_topics` theo từ điển | **ĐÃ BỎ** | Semantic candidate retrieval và cosine similarity |
| 5 | Lexical overlap gate (từ khóa giao nhau) | **ĐÃ BỎ** | Embedding cosine score threshold kết hợp verified hydration |
| 6 | Keyword / Bigram / Number-overlap bonuses | **ĐÃ BỎ** | Semantic ranking dựa trên requirement embedding và path support |
| 7 | Facet bonus theo regex trong ranking | **ĐÃ BỎ** | Semantic relevance scoring + depth penalty có kiểm chứng |
| 8 | Chọn toàn bộ tài liệu vì title/alias khớp | **ĐÃ BỎ** | Chỉ hydrate đúng các Fact và Entity vượt ngưỡng semantic match |
| 9 | BFS seed lookup bằng alias từ điển | **ĐÃ BỎ** | Seed BFS là Entity semantic hits và endpoints của Fact semantic hits |
| 10 | Coordinator mở rộng query bằng `concepts()` | **ĐÃ BỎ** | Mở rộng qua liên kết graph vật lý `Entity --SUBJECT_OF--> Fact --OBJECT--> Entity` |
| 11 | Fallback về lexical khi semantic lỗi / index thiếu | **ĐÃ BỎ** | Báo `RetrievalUnavailable` hoặc `DependencyUnavailable`, từ chối trả lời không căn cứ; tuyệt đối không fallback lexical |
| 12 | Context selector / Quoted fallback lọc lại bằng từ khóa cũ | **ĐÃ BỎ** | Quoted fallback và excerpt trích xuất trực tiếp từ context đã chọn qua graph |
| 13 | Hardcoded policy answers trong `query_guidance` | **ĐÃ BỎ** | `query_guidance` chỉ phân luồng clarification/restricted_data; không tự trả hạn mức/điều kiện hưởng |

---

## 2. Các Call Sites Đã Chuyển Đổi

| Call Site | Vị trí file / hàm | Trước thay đổi | Sau thay đổi |
|---|---|---|---|
| 1 | `app/rag/graph_search.py` -> `GraphSearch.search` | Chạy hybrid lexical + alias bonus + topic match | Trở thành facade mỏng gọi trực tiếp `GraphRetrievalCoordinator.retrieve` |
| 2 | `app/rag/graph_search.py` -> `GraphSearch._search` | Tìm kiếm Cypher dựa trên từ điển và regex | Tìm kiếm semantic index -> hydrate Neo4j -> rank semantic |
| 3 | `app/rag/service.py` -> `HRKnowledgeBase.answer` | Phân nhánh `multihop_enabled` vs `_legacy_graph_answer` (lexical) | Chuyển toàn bộ câu direct và compound về `_unified_graph_answer` sử dụng `GraphRetrievalCoordinator` |
| 4 | `app/rag/service.py` -> `_unified_graph_answer` | Chưa có hoặc phụ thuộc cờ cũ | Pipeline chính thức: requirements planning -> `GraphRetrievalCoordinator.retrieve` -> LLM với ngữ cảnh graph |
| 5 | `scripts/build_semantic_graph_index.py` | Export dùng nhãn cứng hoặc scope ngầm định | Đọc và ghi đúng scope tham số (`scope=scope`), hash payload thực tế |
| 6 | `scripts/run_benchmark_bc.py` | Benchmark A/B cũ | Benchmark Strategy B (Embedding-only) vs Strategy C (Embedding + BFS) |

---

## 3. Các Utility Giữ Lại Và Lý Do Nghiệp Vụ

| Module / Utility | Chức năng cụ thể | Lý do giữ lại (Không phải lexical search) |
|---|---|---|
| `app/rag/aliases.py` -> `aliases_for` | Tra cứu alias theo metadata tài liệu | Phục vụ document loader và ingestion validation; **không** dùng trong runtime search ranking |
| `app/rag/graph_schema.py` -> `normalized`, `ENTITY_TYPES` | Chuẩn hoá tên node (ví dụ: title case, whitespace) | Đảm bảo tính nhất quán định danh node trong graph Neo4j |
| `phrase(text)` | Chuyển chữ thường, bỏ dấu tiếng Việt, loại bỏ ký tự đặc biệt | Dùng cho logging an toàn, so sánh tên tài liệu và so khớp ID |
| `Neo4jStore.query(..., scope=...)` | Kiểm tra scope, generation, version, approval digest | Data integrity and multi-tenant security verification |
| `app/rag/conversation.py` | Nhận diện smalltalk, lịch sử hội thoại, bounded history | Bảo toàn tính năng hội thoại cơ bản và giải quyết câu hỏi tiếp nối |
| `app/rag/query_guidance.py` | Nhận diện câu hỏi đòi hỏi thông tin riêng tư / nhạy cảm | Bảo vệ dữ liệu cá nhân (restricted data), yêu cầu làm rõ ý định khi quá mơ hồ |

---

## 4. Bằng Chứng Xác Nhận Không Còn Đường Lexical Fallback Trong Runtime

1. **Kiểm tra mã nguồn `GraphRetrievalCoordinator`:**
   - Trong `app/rag/graph_retrieval.py`, khi `IndexRegistry.load_current()` trả về `None` hoặc ném ngoại lệ (`StaleIndexError`, `CorruptIndexError`, `IncompatibleIndexError`), hệ thống ném trực tiếp `RetrievalUnavailable`. Không có bất kỳ lệnh gọi nào đến từ điển hay regex search.
2. **Kiểm tra `_unified_graph_answer` trong `app/rag/service.py`:**
   - Khi `GraphRetrievalCoordinator` ném `RetrievalUnavailable` hoặc `GraphUnavailable`, service trả về câu trả lời thông báo hệ thống bảo trì / tạm thời không khả dụng, không gọi LLM suy diễn và không gọi lexical search fallback.
3. **Kiểm tra Gate 6 của Benchmark:**
   - Qua toàn bộ 100 test cases của benchmark đa ngữ (Vietnamese, English, Multi-intent, OOD, Trap, Direct Control), số lượng trường hợp fallback lexical ghi nhận là **0/100 (0 cases)**.
