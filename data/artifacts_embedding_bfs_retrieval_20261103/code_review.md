# Code Review: Khắc Phục Toàn Diện Các Vấn Đề Semantic Entry & Graph Retrieval (Mục A - I)

**Dự án:** HR Graph Assistant  
**Ngày thực hiện:** 2026-11-03  
**Tài liệu đối chiếu:** `docs/codex_review_semantic_entry_20261103.md` & `docs/plan_embedding_bfs_only_antigravity_20261103.md`  
**Trạng thái kiểm thử:** 65/65 tests PASS (`tests/test_embedding_bfs_retrieval.py`, `tests/test_semantic_graph_entry.py`, `tests/test_graph_bfs.py`)

---

## Bảng Tổng Hợp Trạng Thái Khắc Phục (A - I)

| Mục | Nội dung vấn đề (Codex Review) | File & Vị trí khắc phục | Trạng thái |
|---|---|---|---|
| **A** | Entity semantic hit không có từ trùng bị bỏ rơi khỏi Fact list; chỉ giữ Fact khi trùng direct fact hit | `app/rag/semantic_linking.py` (`hydrate_semantic_candidates`), `app/rag/graph_retrieval.py` | **ĐÃ KHẮC PHỤC** |
| **B** | Bỏ qua kiểm tra version ambiguity (`ambiguous=[]`); thiếu nhất quán bộ lọc scope, quarantine, date | `app/rag/semantic_linking.py` (`get_ambiguous_document_sources`), `app/rag/graph_retrieval.py` | **ĐÃ KHẮC PHỤC** |
| **C** | Thiếu kiểm tra tính tương thích index/encoder (model name, revision, dimension, prefixes, pooling) | `app/rag/semantic_index.py` (`verify_backend_compatibility`, `IncompatibleIndexError`) | **ĐÃ KHẮC PHỤC** |
| **D** | Cache không nhận biết khi current pointer đổi build_id dù generation không đổi | `app/rag/semantic_index.py` (`IndexRegistry.load_current`, `build_id` property) | **ĐÃ KHẮC PHỤC** |
| **E** | Builder đọc `settings.neo4j_scope` rồi gán nhãn scope khác khi export | `scripts/build_semantic_graph_index.py`, `app/rag/neo4j_store.py` (`query` explicit scope) | **ĐÃ KHẮC PHỤC** |
| **F** | `source_digest` chỉ đại diện danh sách title, không đại diện payload thực tế | `scripts/build_semantic_graph_index.py` (hash toàn bộ facts/entities text payload) | **ĐÃ KHẮC PHỤC** |
| **G** | Tokenizer không giới hạn embedding input, làm tràn ngữ cảnh khi có qualifiers | `app/rag/embeddings.py` (cắt theo `max_seq_length = 512` của model) | **ĐÃ KHẮC PHỤC** |
| **H** | Format sidecar ID thiếu tính ổn định (stable identity); nguy cơ sửa graph | `app/rag/citation_registry.py` (`stable_fact_key`), `app/rag/semantic_linking.py` | **ĐÃ KHẮC PHỤC** |
| **I** | Candidate overfetch không có giới hạn, cửa sổ không hợp lệ chiếm hết budget | `app/rag/graph_retrieval.py`, `app/rag/semantic_linking.py` (`LIMIT $limit`, hub pruning) | **ĐÃ KHẮC PHỤC** |

---

## Chi Tiết Kỹ Thuật Từng Hạng Mục

### Mục A: Độc Lập Giữa Entity Hits Và Fact Hits, Giữ Vững Nguồn Gốc & Seed Binding

- **Hiện tượng cũ:** Khi tìm kiếm ngữ nghĩa, các Fact kề với Entity seed chỉ được xem xét nếu chính Fact đó cũng xuất hiện trong danh sách Direct Semantic Fact Hits. Điều này làm mất đi các liên kết graph có giá trị chỉ vì câu hỏi của người dùng nêu tên Entity mà không dùng đúng động từ trong Fact.
- **Giải pháp triển khai:**
  - Trong `hydrate_semantic_candidates` (`app/rag/semantic_linking.py`), query Cypher `HYDRATE_ENTITIES` truy xuất trực tiếp các Facts mà Entity là Subject hoặc Object mà không phụ thuộc vào `fact_ids`.
  - Mỗi Fact được gán nhãn rõ ràng: `origin="semantic_fact"` (depth 0, khi được tìm trực tiếp bởi Fact embedding) hoặc `origin="semantic_entity"` (depth 1, khi được tìm thấy qua kề với Entity hit).
  - Giữ trường `seed_id` liên kết chặt chẽ với Entity nguồn, không coi mọi Fact của Entity là tương đương (lọc bỏ các đại từ xưng hô chung như "we", "us", "you", "our").

### Mục B: Xác Minh Tính Nhất Quán và Ambiguity Trước Khi Hydrate

- **Hiện tượng cũ:** Code cũ truyền `ambiguous=[]` trong một số truy vấn, dẫn đến việc các văn bản có nhiều phiên bản chưa được phân định rõ ràng (chưa duyệt, hết hiệu lực, hoặc xung đột ngày) vẫn bị nạp vào ngữ cảnh.
- **Giải pháp triển khai:**
  - `get_ambiguous_document_sources(tx, scope, status, as_of)` được gọi trước khi hydrate bất kỳ ứng viên nào.
  - Cypher hydration áp dụng đồng nhất các điều kiện: `scope = $scope`, `status = $status`, `d.effective_from <= $as_of` (nếu có), và loại trừ các tài liệu nằm trong danh sách `ambiguous`.
  - Nếu nguồn tài liệu bị xung đột phiên bản, hệ thống loại bỏ khỏi candidate pool và ghi log trace cảnh báo thay vì âm thầm trả lời sai.

### Mục C: Kiểm Tra Tương Thích Tuyệt Đối Giữa Encoder và Index (Index Compatibility)

- **Hiện tượng cũ:** Khi đổi mô hình embedding sang mô hình khác cùng số chiều (dimension), index cũ vẫn được tải mà không báo lỗi, gây ra sai lệch hoàn toàn về mặt hình học vector không gian.
- **Giải pháp triển khai:**
  - Bổ sung ngoại lệ `IncompatibleIndexError` trong `app/rag/semantic_index.py`.
  - Phương thức `verify_backend_compatibility(backend)` kiểm tra 7 trường thông tin nghiêm ngặt:
    1. `model_name` (phải trùng khớp chính xác);
    2. `model_revision` (pinned git commit hash);
    3. `dimension` (768);
    4. `query_prefix` và `passage_prefix` (ví dụ: `query: ` và `passage: ` của E5);
    5. `pooling_strategy` (mean pooling);
    6. `normalize_embeddings` (L2 normalization);
    7. `text_builder_version` và `scope`.
  - Nếu không tương thích, hệ thống ném `IncompatibleIndexError` ngay lập tức, kích hoạt cơ chế `RetrievalUnavailable` mà không fallback sang lexical search.

### Mục D: Cache Nhận Biết Sự Thay Đổi Của Build Pointer

- **Hiện tượng cũ:** Khi build lại index (tạo build mới) cho cùng một graph generation, `IndexRegistry` giữ cache dựa trên `(scope, generation)` nên không tải index mới.
- **Giải pháp triển khai:**
  - `SemanticIndex` có thuộc tính `build_id` đọc từ `manifest.json`.
  - `IndexRegistry.load_current()` kiểm tra `current` symlink / pointer trên đĩa. Nếu thư mục build thực tế khác với `cached_index.build_id`, cache bị huỷ bỏ (evicted) và build mới được tải ngay lập tức.

### Mục E: Builder Xuất Đúng Scope Được Yêu Cầu

- **Hiện tượng cũ:** Script build đọc `settings.neo4j_scope` thay vì tôn trọng đối số CLI `--scope`, dẫn đến việc index được lưu với nhãn scope không đúng với dữ liệu Neo4j thực sự được truy vấn.
- **Giải pháp triển khai:**
  - `scripts/build_semantic_graph_index.py` nhận tham số `scope` rõ ràng và truyền `scope=scope` vào tất cả các lời gọi `Neo4jStore.query(..., scope=scope)`.
  - Sửa `Neo4jStore.query` trong `app/rag/neo4j_store.py` để chấp nhận tham số `scope` truyền vào từ bên ngoài, chỉ fallback về `settings.neo4j_scope` khi người gọi không cung cấp.

### Mục F: Source Snapshot Digest Đại Diện Cho Dữ Liệu Thực Tế

- **Hiện tượng cũ:** `source_snapshot_digest` chỉ băm danh sách các tiêu đề tài liệu (`d.title`), dẫn đến trường hợp nội dung văn bản hoặc Facts bên trong thay đổi nhưng hash vẫn giữ nguyên.
- **Giải pháp triển khai:**
  - `scripts/build_semantic_graph_index.py` tính `source_snapshot_digest` bằng cách băm chuỗi văn bản thực tế của tất cả các Facts (Subject, Predicate, Object, Evidence) và Entities trong scope được sắp xếp theo thứ tự xác định (deterministic order).

### Mục G: Tokenizer Giới Hạn Chiều Dài Input Embedding Chuẩn Xác

- **Hiện tượng cũ:** Chuỗi đưa vào embedding gồm prefix + triple + qualifiers có thể vượt quá `max_seq_length` của transformer, gây cắt cụt không kiểm soát hoặc lỗi out-of-memory.
- **Giải pháp triển khai:**
  - `EmbeddingBackend` sử dụng tokenizer chính thức của mô hình (`intfloat/multilingual-e5-base`), giới hạn `max_seq_length = 512`.
  - Khi hydrate ngược lại từ Neo4j, hệ thống luôn map về nguyên bản toàn bộ Fact và Chunk tương ứng trong cơ sở dữ liệu đồ thị, bảo toàn toàn bộ bằng chứng pháp lý gốc.

### Mục H: Định Danh Fact Ổn Định (Stable Identity) & Không Thay Đổi Graph

- **Hiện tượng cũ:** Sidecar index sử dụng các ID tạm thời hoặc tự sinh, có thể dẫn đến việc cập nhật lại Neo4j để đồng bộ ID.
- **Giải pháp triển khai:**
  - Sidecar index lưu trữ `identity` dựa trên `fact_id` nguyên bản của schema v3 trong Neo4j.
  - Hàm `stable_fact_key(fact)` kết hợp `(scope, fact_id, source_doc)` để tạo khóa ổn định, không chỉnh sửa bất kỳ node hay quan hệ nào trên đồ thị Neo4j.

### Mục I: Giới Hạn Overfetch & Pruning Hub Nodes Phù Hợp

- **Hiện tượng cũ:** Các node phổ quát có bậc rất cao (hub nodes) như `Employee`, `Made Tech`, `We`, `Application` có hàng nghìn cạnh liên kết, làm bùng nổ không gian tìm kiếm và tiêu tốn toàn bộ ngân sách truy vấn.
- **Giải pháp triển khai:**
  - Bổ sung `GENERIC_HUB_NAMES` (chứa các danh từ chung và đại từ nhân xưng như `"employee"`, `"company"`, `"we"`, `"us"`, `"you"`, `"your"`).
  - Không thu hoạch các node này làm seed mở rộng đồ thị, và không cho phép chúng đóng vai trò làm bridge entity trong quá trình duyệt BFS.
  - Áp dụng `LIMIT $limit` trong câu lệnh Cypher `CALL (e) { ... }`, bảo đảm thời gian truy vấn đồ thị luôn dưới 500 ms.
