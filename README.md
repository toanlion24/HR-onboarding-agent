# HR Graph Assistant — Neo4j primary

## So sánh với RAG thuần

Ứng dụng có thêm chế độ **RAG thuần**: embedding tài liệu gốc → cosine search
trên chunk → LLM trả lời có citation. Chọn RAG thuần/GraphRAG trên thanh đầu trang;
API nhận `mode: "rag"` hoặc `mode: "graphrag"` (mặc định).

```sh
python -m scripts.build_vector_index
python -m scripts.compare_rag_graphrag --uri bolt://127.0.0.1:7688 --output data/rag_comparison/run01
```

Xem [hướng dẫn RAG và benchmark](docs/rag-comparison.md) để xây index trong Docker,
chạy thí nghiệm câu trả lời và đọc các giới hạn của phép so sánh. Nội dung Neo4j
primary bên dưới mô tả nhánh GraphRAG.

Kết quả chạy thực tế: [báo cáo so sánh ngày 15/12/2026](docs/rag-comparison-results-20261215.md).

Tài liệu → chunks → facts có evidence → **Neo4j** → truy vấn Cypher và xếp hạng
evidence → LLM trả lời kèm citation. Neo4j lưu cả nội dung chunk, alias và
metadata. Ứng dụng không mở SQLite và không fallback sang graph khác.
Ranking lexical chạy bằng Python; chưa có suy luận multi-hop theo nghiệp vụ.

Corpus hiện tại: **173 tài liệu tiếng Anh gốc Made Tech Handbook**. Đã phục hồi
nguyên trạng graph trước khi Việt hóa: 1.532 chunk, 6.431 entity, 6.728 fact.
Bản tiếng Việt và các annotation chính sách Việt Nam đã được bỏ khỏi dữ liệu
hoạt động; không tự gắn annotation Việt Nam khi ingest. Chatbot vẫn có thể trả
lời bằng tiếng Việt, sử dụng tài liệu nguồn tiếng Anh.

Xem [hồ sơ phục hồi](data/graph_optimization/english_restoration_20261025/report.md)
và [trạng thái phục hồi JSON](data/english_restoration.json). Các báo cáo Việt hóa,
bộ 200 câu tiếng Việt và review 50 câu cũ là lịch sử của corpus đã ngừng sử dụng;
không dùng điểm đó để kết luận chất lượng graph tiếng Anh đang hoạt động.
Kiểm tra retrieval với bộ nguồn tiếng Anh trong `graph_retrieval_gold.json` và
`graph_retrieval_holdout.json`; kết quả nằm trong hồ sơ phục hồi.

## Chạy

**Cách nhanh nhất (một lệnh):** mở Docker Desktop, rồi chạy trong thư mục repo:

- Windows (PowerShell): `powershell -ExecutionPolicy Bypass -File setup.ps1`
- macOS / Linux: `./setup.sh`

Script tạo `.env` (hỏi `GEMINI_API_KEY`), khởi động Neo4j, build image, dựng đồ thị
lần đầu, dựng chỉ mục RAG thuần, rồi mở http://localhost:8060. Chạy lại an toàn: bước
nào đã xong sẽ được bỏ qua. Lần đầu cần khoảng 8 GB RAM, 10 GB ổ trống và có thể mất
một đến vài giờ vì phải gọi Gemini cho từng đoạn tài liệu.

Làm thủ công:

1. Cấu hình `.env` theo `.env.example` với kết nối LLM và Neo4j.
2. Chạy `docker compose up -d --build` nếu graph primary đã được khởi tạo.
3. Mở http://localhost:8060. Neo4j Browser: http://localhost:7475.

Với cài đặt mới chưa có graph:

```sh
docker compose up -d neo4j
docker compose build hr-agent
docker compose run --rm --no-deps hr-agent python -m scripts.reindex_graph
docker compose up -d hr-agent
```

API chỉ khởi động khi graph schema v3 sẵn sàng. Graph local đã phục hồi corpus
tiếng Anh; không cần re-index lại chỉ để khởi động ứng dụng.

## Hướng Dẫn Vận Hành Pilot Nội Bộ

Xem tài liệu chi tiết tại [docs/pilot_runbook.md](docs/pilot_runbook.md).
- **Cấu hình Pilot**: GRAPH_BFS_ENABLED=true, GRAPH_SEMANTIC_SCORE_THRESHOLD=0.80, AUTO_RECOVER_INDEX=true.
- **Kiểm tra Readiness**: GET /api/health trả về 200 với graph_ready: true, semantic_index_ready: true, và graph_generation == index_generation.
- **Đồng bộ tự động**: Khi duyệt tài liệu qua pprove_upload hoặc kb.ingest(), semantic index tự động được build và đồng bộ với thế hệ Neo4j mới nhất; các lần ingest không có thay đổi sẽ tự động bỏ qua reindex.
- **Tự phục hồi lỗi**: Khi phát hiện index stale/thiếu, /api/chat tự động phục hồi index mới nhất hoặc trả về HTTP 503 có cấu trúc khi dependency chưa sẵn sàng.

## Kiến trúc Unified Embedding → BFS

Hệ thống truy xuất đồ thị ngữ nghĩa dùng embedding để tìm seed và BFS để mở rộng graph trong các giới hạn cấu hình:

```
Embedding
  ├─ Entity → xác thực → seed BFS
  └─ Fact → lấy và xác thực fact + bằng chứng (depth 0)
                          └─ entity hai đầu → seed BFS
BFS (depth 1..N) → chấm điểm ngữ nghĩa → chọn context → sinh câu trả lời
```

### 1. Hợp nhất mở rộng thực thể vào BFS
- **Không hydrate fact kề ngoài BFS**: Việc hydrate entity chỉ xác thực tồn tại của entity seed trong Neo4j authoritative graph, không mở rộng fact kề.
- **Shortest depth guarantee**: Fact tìm trực tiếp bằng embedding có depth 0; fact kề seed có depth 1; mở rộng tiếp có depth 2+. Khi một fact được tìm theo nhiều đường, hệ thống luôn giữ độ sâu nhỏ nhất và hợp nhất provenance keys.
- **Khi tắt BFS (`GRAPH_BFS_ENABLED=false`)**: Chỉ sử dụng fact tìm trực tiếp bằng embedding (depth 0); không mở rộng thực thể.

### 2. Ngân sách và độ công bằng BFS
- **Phân bổ theo thực thể**: Áp giới hạn fact `$per_entity_limit` trên từng entity trước khi UNWIND và gộp batch, đảm bảo hub dày đặc không chiếm hết ngân sách của các thực thể khác.
- **Chia sẻ seed công bằng (Round-robin)**: Khi câu hỏi có nhiều requirement, seed được phân bổ luân phiên đều giữa các requirement.
- **Phân biệt trạng thái duyệt**: Phân biệt `fully_explored_entities` với `partially_explored_entities` (có lưu offset để tiếp tục duyệt lượt sau nếu cần).
- **Khử trùng lặp và chu trình**: Ngăn vòng lặp qua `visited_entities`, phân biệt rõ `db_rows_read` (số hàng đọc từ DB) và `unique_facts_admitted` (số fact độc nhất nhận vào).

### 3. Duyệt BFS theo lớp
- **Giao dịch ngắn hạn**: Hydration và mỗi lớp BFS chạy trong giao dịch đọc Neo4j riêng biệt; không giữ giao dịch mở trong khi chấm điểm hoặc gọi model.
- **Kiểm tra nhất quán đồ thị (Generation Consistency)**: Kiểm tra `generation` và `revision` của graph sau mỗi lượt. Nếu đồ thị thay đổi giữa chừng, hệ thống fail-closed với `GraphConsistencyError`.
- **Trace theo lớp**: Ghi nhận frontier, fact mới/trùng, số candidate, thời gian, ngân sách còn lại và lý do dừng.

### Cấu hình Feature Flags

Các biến môi trường trong `.env`:
- `GRAPH_BFS_ENABLED` (mặc định: `true`): Bật/tắt mở rộng đồ thị BFS.

## API và giao dịch

- `/api/health`: `graph_store=neo4j`, `neo4j_role=primary` và revision.
- `/api/graph/search?q=...`: retrieval không gọi model.
- `/api/graph/nodes`: lọc/paginate Entity theo label/tag.
- `/api/stats`: thống kê trực tiếp Neo4j.
- `/api/chat`: evidence Neo4j → LLM; không có context thì từ chối.
- `/api/ingest`, `/api/upload`: chuẩn bị/xác thực trước khi xuất bản.

Một giao dịch Neo4j xuất bản toàn bộ batch. Extraction/ghi lỗi thì rollback;
writer chuẩn bị trên generation cũ trả 409. `reset=true` thay toàn bộ scope,
bao gồm nguồn bị gỡ; `reset=false` thay nguồn trong batch, giữ nguồn khác.
Các scope khác không bị xóa. Ingest hiện vẫn chuẩn bị cả folder tài liệu.

Alias lưu trong Neo4j. Approval/version ở Document/Chunk/Fact, metadata intrinsic
ở Entity. Cache chỉ giữ catalog alias, được làm mới theo GraphState generation.
Thao tác qua API/scripts để generation được cập nhật; ad-hoc Cypher phải tuân thủ
cùng cơ chế, tránh catalog cũ.

Neo4j mất kết nối trả 503. LLM timeout trả 504; retry có giới hạn. Cấu hình
timeout/retry nằm trong `.env.example`.

Chat ưu tiên Gemini, chuyển sang Groq khi gặp giới hạn quota, timeout hoặc lỗi
tạm thời. Cấu hình `GEMINI_API_KEY`, `GROQ_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL`
và cặp `LLM_FALLBACK_BASE_URL`/`LLM_FALLBACK_MODEL` theo `.env.example`.
Mỗi lượt chat có chung ngân sách thời gian và một slot concurrency cho cả hai API.
API đang lỗi được tạm bỏ qua theo cooldown; hết cooldown sẽ ưu tiên Gemini lại.
Lỗi khóa/cấu hình trả về rõ ràng để sửa. Response ghi `provider`, `model`,
`fallback_used`, `provider_errors`; cả hai API lỗi thì trả lỗi có `Retry-After`.
Cooldown lưu trong tiến trình, được đặt lại khi restart. Ingest/extraction vẫn dùng
API chính; cơ chế chuyển API này áp dụng cho câu trả lời chat.
Kiểm thử Gemini/Groq nằm trong `tests/test_llm_gateway.py`.

## Bảo trì và đánh giá

Chạy trong container, ví dụ `docker compose exec hr-agent python -m scripts.backup_graph`:

```sh
python -m scripts.backup_graph
python -m scripts.update_node_metadata
python -m scripts.update_node_metadata --apply
python -m scripts.update_graph_aliases --apply
python -m scripts.reindex_graph
python -m scripts.evaluate_neo4j
python -m scripts.evaluate_graph_answers
```

Metadata/alias xem trước theo mặc định, có backup trước khi apply. Re-index có
checkpoint. `evaluate_neo4j` đo retrieval production, ghi
`data/graph_optimization/neo4j_primary_evaluation.md/json`.
`evaluate_graph_answers` chỉ thu câu trả lời để Codex chấm, không tự gọi Gemini
judge. Điểm trước migration được giữ làm lịch sử, không gán sang runtime mới.

Kiểm thử: `python -m unittest discover -s tests -q`. Đặt `RUN_NEO4J_TESTS=1`
để chạy kiểm thử Neo4j thật; tests chỉ ghi các scope `hr-test-*`.
Tests hiện hành kiểm tra transaction/version/metadata/retrieval/error của Neo4j.

Importer SQLite một lần và công cụ Việt hóa đã được bỏ khỏi cây mã đang dùng.
Phục hồi hiện dùng snapshot Neo4j qua `scripts.restore_english_corpus`; các backup
nguồn/graph cần thiết vẫn được giữ. Mã cũ và báo cáo lịch sử được lưu trong
`data/backups`, không tham gia runtime hoặc bộ kiểm thử hiện hành.
Chi tiết hiện tại: [Neo4j primary](docs/graph-phase-one.md).

Xem [mục lục đánh giá và review](data/graph_optimization/report.md).

Đã [dọn công cụ và dữ liệu thử nghiệm ngừng sử dụng](data/graph_optimization/cleanup_20261025/report.md).
Cây mã hiện giữ các công cụ Neo4j/đánh giá/phục hồi tiếng Anh; báo cáo cũ và bản
lưu mã đã gỡ nằm trong `data/backups`. Xem [quy trình validation hệ thống](docs/system-validation.md)
để chạy regression, retrieval trên Neo4j thật và chấm câu trả lời end-to-end.
