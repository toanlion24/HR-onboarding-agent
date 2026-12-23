# Kết quả triển khai RAG thuần — 15/12/2026

Đã bổ sung baseline RAG thuần độc lập với Neo4j, API/giao diện chọn chế độ,
script tạo index, công cụ hiệu chỉnh trên development và benchmark chung.
Hướng dẫn vận hành: [rag-comparison.md](rag-comparison.md).

## Cấu hình đã khóa

- Corpus: 173 tài liệu tiếng Anh được duyệt, trùng tập nguồn và hash với Neo4j.
- RAG: 1.602 đoạn, embedding `intfloat/multilingual-e5-base`, revision
  `d128750597153bb5987e10b1c3493a34e5a4502a`, 768 chiều, cosine, top-k 8.
- Ngưỡng RAG 0.78: chọn duy nhất trên 30 câu development, đạt 24/26 exact evidence
  hit ở câu có đáp án. Không dùng bộ 24 câu mới để chọn tham số.
- Ngưỡng graph 0.80, cùng model embedding/revision, graph revision 17 và generation
  `0444f6d3edca4be4bc65704191c023bb`.
- Cùng giới hạn context 16.000 ký tự, cùng định dạng bằng chứng. Đây không phải
  giới hạn token tuyệt đối giống nhau của model sinh.
- Nhánh graph trong benchmark dùng retrieval coordinator, không gọi planner nghiệp
  vụ hay bước sửa câu trả lời riêng của production GraphRAG.

## Retrieval trên 113 câu lịch sử

Đủ **339 record**, không có lỗi hệ thống; corpus, graph và vector index không đổi
trong lượt chạy. Trong 113 câu có 98 supported và 15 unsupported.

| Chế độ | Exact evidence hit / 98 | Tỷ lệ | Source hit | Source MRR | p50 / p95 retrieval |
|---|---:|---:|---:|---:|---:|
| RAG thuần | 92 | 93,88% | 96,94% | 0,8624 | 270,57 / 496,14 ms |
| GraphRAG + BFS | 87 | 88,78% | 95,92% | 0,9388 | 349,61 / 603,73 ms |
| Graph embedding, tắt BFS | 81 | 82,65% | 87,76% | 0,8605 | 238,74 / 414,26 ms |

Exact evidence hit yêu cầu đoạn gold xuất hiện trong **context được đưa cho LLM**,
đúng tài liệu nguồn. Không tính candidate đã tìm thấy nhưng không được chọn.

RAG thuần tìm được nhiều đoạn gold hơn trong lượt này. GraphRAG+BFS có Source MRR
cao hơn, nghĩa là nguồn gold có xu hướng xuất hiện sớm hơn trong thứ tự context.
BFS tăng số câu có exact evidence từ 81 lên 87 so với graph tắt BFS.

Với 15 câu ngoài phạm vi, RAG vẫn đưa context ở 11 câu, GraphRAG+BFS ở 10 câu,
graph tắt BFS ở 8 câu. Những con số này đo retrieval; **không phải** số câu trả lời
bịa hoặc từ chối sai. LLM có thể từ chối dù nhận được context liên quan.

Latency là số đo trên máy local; đã warm-up và đảo thứ tự chế độ theo seed. Một
lượt benchmark khác chạy đồng thời, vì vậy cần chạy lại riêng biệt nếu muốn kết
luận chắc chắn về hiệu năng hoặc công suất phục vụ.

Artifact:
[report](../data/rag_comparison/retrieval_113_calibrated_20261215/report.md),
[summary](../data/rag_comparison/retrieval_113_calibrated_20261215/summary.json),
[từng record](../data/rag_comparison/retrieval_113_calibrated_20261215/records.jsonl),
[trạng thái](../data/rag_comparison/retrieval_113_calibrated_20261215/status.json).

## Tách 30 câu development khỏi bảng kết quả

113 câu ở trên bao gồm 30 câu dùng chọn ngưỡng. Khi chỉ lấy 83 câu lịch sử còn lại
(72 supported, 11 unsupported):

| Chế độ | Exact evidence hit / 72 | Tỷ lệ |
|---|---:|---:|
| RAG thuần | 68 | 94,44% |
| GraphRAG + BFS | 62 | 86,11% |
| Graph embedding, tắt BFS | 61 | 84,72% |

[Summary 83 câu](../data/rag_comparison/retrieval_113_calibrated_20261215/summary_historical_83_excluding_development.json).
Đây vẫn là fixture lịch sử của dự án, không phải đánh giá độc lập từ bên ngoài.

## Bộ câu hỏi mới và đánh giá câu trả lời

[Fixture 24 câu](../tests/fixtures/rag_comparison_holdout_20261215.json) được soạn
trước khi đọc kết quả benchmark: 12 EN/12 VI, gồm 8 câu một nguồn, 8 câu hai nguồn
và 8 câu ngoài phạm vi. Có gold evidence cho từng phần của câu nhiều nguồn.
Các cặp EN/VI cùng chủ đề không phải các quan sát thống kê độc lập.

Lượt sinh câu trả lời dùng chung Gemini `gemini-3.5-flash-lite`, SYSTEM_PROMPT,
tham số sinh, tối đa 1.024 token đầu ra và kiểm tra cú pháp citation. Tắt fallback
provider. Lượt đầu có lỗi quota 429 nên được giữ làm log chẩn đoán, không dùng
như một phép so sánh đầy đủ. Lượt chạy lại giãn cách API tối thiểu 6 giây.

Lượt chạy lại đã hoàn thành đủ **48/48 record, không lỗi, không fallback model**.
Trong 24 câu có 16 supported và 8 unsupported:

| Chế độ | Exact evidence hit / 16 | Tỷ lệ | Lần gọi LLM | Input / output tokens tổng |
|---|---:|---:|---:|---:|
| RAG thuần | 9 | 56,25% | 21 | 56.110 / 1.437 |
| GraphRAG + BFS | 3 | 18,75% | 20 | 31.981 / 1.840 |

Cả hai nhánh đưa context cho 6/8 câu unsupported. Token tổng bao gồm prompt;
không dùng các số token này để suy giá tiền khi chưa có bảng giá của tài khoản.
Điểm strict gold giảm rõ ở bộ mới, nhất là câu hỏi hai nguồn và cách diễn đạt
tiếng Việt mới; cần kiểm tra từng câu và nguồn tương đương khi chấm câu trả lời.

Artifact:
[report 24 câu](../data/rag_comparison/new_24_answers_paced_20261215/report.md),
[summary theo nhóm](../data/rag_comparison/new_24_answers_paced_20261215/summary.json),
[48 phiếu review ẩn tên](../data/rag_comparison/new_24_answers_paced_20261215/blind_review.json),
[mapping để mở tên sau khi chấm](../data/rag_comparison/new_24_answers_paced_20261215/review_mapping.json),
[trạng thái](../data/rag_comparison/new_24_answers_paced_20261215/status.json).

Người review dùng phiếu ẩn tên hệ thống, chấm độ đúng, điều kiện/ngoại lệ, citation
hỗ trợ claim và từ chối đúng. Chỉ mở mapping sau khi chấm. Chưa có điểm correctness
độc lập từ giảng viên hoặc người review.

Gold retrieval gắn với các đoạn/tài liệu cụ thể. Một câu trả lời vẫn có thể được
hỗ trợ bởi đoạn tương đương ở tài liệu khác, dù exact evidence hit bị tính thiếu.
Ví dụ yêu cầu VPN xuất hiện cả ở tài liệu hybrid working và hướng dẫn mang laptop
ra nước ngoài. Vì vậy không đổi tên chỉ số exact evidence thành “answer accuracy”.

## Chi phí xây index và kiểm tra

- Lượt xây vector index đầu tiên: 562,12 giây trên CPU, gồm cold start; không gọi
  LLM và không trích entity/fact.
- Mỗi build: khoảng 4,92 MB vector và 2,13 MB nội dung/metadata, chưa tính model
  embedding đã có trong cache. Các build cũ được giữ để rollback.
- Lượt xác minh/xây lại dùng cache: tái sử dụng 1.602 vector, không embedding lại.
- Chưa đo lại chi phí xây graph; không suy ra tỷ lệ tiết kiệm ingest từ benchmark này.
- 376 Python tests: 324 đạt, 52 bài bỏ qua theo cấu hình; 3 frontend tests: đạt.
- API RAG đã trả câu trả lời thật có citation; index health báo healthy.

Tập mới do người triển khai soạn nên cần được giảng viên review trước khi dùng
để kết luận khả năng tổng quát. Kết quả hiện tại hỗ trợ so sánh cách truy xuất trên
corpus dự án; chất lượng hội thoại đầy đủ của API production cần đánh giá riêng.
