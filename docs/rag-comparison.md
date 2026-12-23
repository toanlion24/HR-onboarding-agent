# RAG thuần và GraphRAG

Nhánh `rag` truy xuất trực tiếp các đoạn tài liệu gốc bằng embedding và cosine similarity.
Không dùng entity, fact, alias, BFS hoặc Neo4j. Nhánh `graphrag` giữ luồng GraphRAG hiện có.
Model embedding và revision được lấy chung từ `GRAPH_EMBEDDING_MODEL` và
`GRAPH_EMBEDDING_REVISION` để tránh thay đồng thời model và cách truy xuất.

## Chạy RAG thuần

Cài dependency theo `requirements.txt` và `requirements-semantic.txt`, rồi tạo index:

```powershell
python -m scripts.build_vector_index
```

Nếu chạy trong Docker, khởi động ứng dụng rồi xây index trong container:

```powershell
docker compose up -d --build hr-agent
docker compose exec hr-agent python -m scripts.build_vector_index
```

Mở ứng dụng tại `http://localhost:8060` và chọn **RAG thuần** ở thanh đầu trang.
Chuyển chế độ sẽ bắt đầu cuộc hội thoại mới để tránh trộn lịch sử hai hệ thống.
Nút **Re-index documents** cập nhật index của chế độ đang chọn. Upload/duyệt tài liệu
vẫn dùng quy trình GraphRAG hiện có; sau khi duyệt, chọn RAG thuần và bấm re-index
để cập nhật vector index. RAG không tự lấy các file upload chưa duyệt.

API:

```http
POST /api/chat
Content-Type: application/json

{"message":"Nhân viên bán thời gian được bao nhiêu ngày nghỉ phép?","mode":"rag","history":[]}
```

- `mode=graphrag` là mặc định để giữ tương thích client cũ.
- `GET /api/rag/health` kiểm tra index RAG độc lập.
- `POST /api/rag/reindex` xây index theo background job; theo dõi `/api/jobs/{id}`.
- `GET /api/rag/search?q=holiday&limit=8` trả chunk, context và trace, không gọi LLM.
- Thiếu/cũ/hỏng index trả HTTP 503 với `code=rag_index_unavailable` và lệnh rebuild.

Vector index lưu tại `data/vector_indexes`, có build bất biến, checksum, manifest và
con trỏ xuất bản nguyên tử. Mỗi lượt truy xuất kiểm tra hash tài liệu và metadata,
đồng thời kiểm tra model/revision. File bị thay đổi hoặc tài liệu bị rút duyệt khiến
index cũ bị từ chối. Chỉ index tài liệu approved, có reviewer, không nằm trong tương
lai và khớp `approval_sha256` nếu metadata có trường đó. Ngày hiệu lực dùng ngày
máy chủ; chạy lại build khi một tài liệu mới đến ngày hiệu lực.

Chunk sử dụng loader hiện có, sau đó chia cửa sổ tối đa 1.200 ký tự với phần chồng
160 ký tự để xử lý các đoạn dài. Nếu vượt giới hạn token của encoder, tiếp tục chia
theo tokenizer để không âm thầm mất phần cuối khi embedding. Đây là lựa chọn baseline cần được ghi nhận khi
so sánh; không giả định chunk RAG có cùng số lượng hoặc identity với chunk graph.

Các tham số:

| Biến | Mặc định | Ý nghĩa |
|---|---:|---|
| `RAG_INDEX_DIR` | `data/vector_indexes` | Thư mục index độc lập |
| `RAG_TOP_K` | 8 | Số chunk tối đa sau cosine search |
| `RAG_SCORE_THRESHOLD` | 0.78 | Ngưỡng cosine, đã chọn trên development |
| `RAG_CONTEXT_MAX_CHARS` | 16000 | Giới hạn context, tính cả nguồn/metadata |

Không dùng cosine score như xác suất câu trả lời đúng. Nếu không có context thì
không gọi LLM. Câu trả lời có citation không hợp lệ hoặc thiếu citation sẽ được
thay bằng thông báo chưa có thông tin; kiểm tra cú pháp này không chứng minh nguồn
hỗ trợ mọi claim. Lưu output gốc và kết quả kiểm tra để review.

Hiệu chỉnh ngưỡng trên tập development trước khi khóa cấu hình thí nghiệm:

```powershell
python -m scripts.calibrate_vector_retrieval `
  --output data/rag_comparison/development_calibration_run01
```

Script chỉ dùng `graph_retrieval_gold.json` theo mặc định, ưu tiên recall trích
đoạn gold; nếu bằng nhau thì giảm context cho câu ngoài phạm vi, rồi chọn ngưỡng
cao hơn. Kết quả nằm trong `calibration.json`; script không tự sửa cấu hình.
Không truyền tập kiểm định vào script này nếu muốn giữ tập đó chưa dùng để tuning.

## Benchmark truy xuất

Lệnh sau chạy đủ 113 câu lịch sử trên hai nhánh, không gọi LLM:

```powershell
python -m scripts.compare_rag_graphrag `
  --uri bolt://127.0.0.1:7688 `
  --output data/rag_comparison/retrieval_run01
```

Thêm `--modes rag graphrag graph_no_bfs` để đo riêng tác động của BFS.
`graph_no_bfs` vẫn tìm entity/fact trong graph; không gọi đây là RAG thuần.

Đã bổ sung bộ `tests/fixtures/rag_comparison_holdout_20261215.json` gồm 24 câu
soạn mới trước khi xem kết quả benchmark: 12 EN/12 VI, 8 tra cứu một nguồn,
8 tổng hợp hai nguồn và 8 câu ngoài phạm vi. Chưa dùng bộ này để chỉnh tham số.
Đây là tập do người triển khai soạn, cần giảng viên/người review xác nhận độc lập;
không coi nó là đánh giá mù từ bên thứ ba. Với câu nhiều nguồn, exact evidence hit
chỉ đúng khi context có **đủ mọi** trích đoạn gold cùng tài liệu tương ứng.

```powershell
python -m scripts.compare_rag_graphrag `
  --uri bolt://127.0.0.1:7688 `
  --fixture tests/fixtures/rag_comparison_holdout_20261215.json `
  --output data/rag_comparison/new_questions_run01
```

Chạy riêng RAG khi Neo4j chưa sẵn sàng:

```powershell
python -m scripts.compare_rag_graphrag `
  --modes rag --output data/rag_comparison/rag_only_run01
```

Runner yêu cầu output mới, kiểm tra graph và vector index có cùng tập tài liệu
approved và cùng hash nội dung, kiểm tra graph semantic index đúng generation,
đóng băng fixture/cấu hình/hash mã nguồn và kiểm tra corpus/graph không đổi sau chạy.
Không tự ingest hay sửa graph để vượt qua điều kiện này. Thứ tự hai nhánh được
đảo theo seed để giảm ảnh hưởng thứ tự chạy. Model và graph query được warm-up
trước khi đo; thời gian nạp model được ghi riêng.

## Benchmark câu trả lời

Chạy smoke trước, sau đó bỏ `--limit` và dùng output mới để chạy đủ:

```powershell
python -m scripts.compare_rag_graphrag `
  --uri bolt://127.0.0.1:7688 --answers --limit 6 `
  --output data/rag_comparison/answers_smoke01
```

`--answers` gọi API LLM thực và sử dụng quota. Runner dùng chung SYSTEM_PROMPT,
LLM, tham số sinh, giới hạn token đầu ra và cơ chế kiểm tra citation cho mọi nhánh.
Tắt fallback provider để mỗi nhánh không vô tình dùng model khác nhau.
Các lần gọi sinh câu trả lời cách nhau ít nhất 6 giây theo mặc định; đổi bằng
`--answer-interval-seconds` theo quota của tài khoản. Lỗi 429 vẫn được ghi riêng,
không biến thành điểm chất lượng thấp hay tự chuyển sang model khác.
Không chạy planner nghiệp vụ hoặc bước sửa câu trả lời riêng của production
GraphRAG trong thí nghiệm này: mục tiêu là tách đóng góp của retrieval.
Vì vậy điểm benchmark này không phải điểm end-to-end của API production GraphRAG.

Hai nhánh được đóng gói theo cùng định dạng nguồn và cùng **giới hạn ký tự context**,
giữ nguyên đoạn bằng chứng, không cắt citation khỏi nội dung. Giới hạn ký tự bằng
nhau không có nghĩa số token của LLM bằng nhau. Token thực được ghi từ provider
ở lượt có câu trả lời. Với báo cáo yêu cầu ngân sách token tuyệt đối giống nhau,
cần bổ sung tokenizer tương ứng model sinh trước khi kết luận thí nghiệm đó.

## Đọc kết quả

- `status.json`: chỉ dùng như lượt hoàn chỉnh khi `valid=true` và đủ số record.
- `config.json`: corpus, hash fixture/runtime, cấu hình, index, model, cold start.
- `records.jsonl`: từng câu/mode, context thực, nguồn, trace, lỗi và câu trả lời.
- `summary.json`: tổng hợp và tách theo EN/VI, supported/unsupported và topic.
- `report.md`: bảng source hit, exact evidence recall, MRR, latency và số lỗi.
- `blind_review.json`: câu hỏi/câu trả lời/nguồn, không ghi tên hệ thống.
- `review_mapping.json`: ánh xạ để mở tên hệ thống sau khi chấm.

Exact evidence hit chỉ đúng khi trích đoạn gold có trong context **cùng nguồn**;
không tính chunk tìm thấy nhưng bị loại khỏi context. `unsupported_context_rate`
chỉ đo việc retrieval trả context cho câu ngoài phạm vi, không phải tỷ lệ hallucination
hay tỷ lệ từ chối sai. Retrieval errors được đếm riêng, không coi là câu trả lời sai.

Người review chấm: độ đúng, đầy đủ điều kiện/ngoại lệ, citation hỗ trợ từng claim,
và từ chối đúng. Không suy điểm correctness từ cosine, exact match hay citation
syntax. 113 câu hiện có đã được dùng khi phát triển hệ thống; cần thêm tập câu
hỏi độc lập để kết luận khả năng tổng quát. Chỉ chỉnh top-k/ngưỡng trên development,
khóa cấu hình trước khi mở tập kiểm định độc lập.

## Kiểm tra

```powershell
python -m unittest discover -s tests -p test_plain_rag.py -v
node --test tests/test_chat_frontend.cjs
python -m unittest discover -s tests -q
```
