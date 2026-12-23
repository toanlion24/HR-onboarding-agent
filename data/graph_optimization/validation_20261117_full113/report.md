# Báo cáo kiểm chứng hệ thống trên graph chính — 17/11/2026

## Kết luận

Đã chạy bộ validation 113 câu trên graph Neo4j chính ở cổng `8060`, không dùng luồng pilot. API hiện healthy, graph scope `hr-onboarding-agent`, revision `17`; semantic index đã sẵn sàng và trùng generation với graph. Trong quá trình kiểm chứng, không ingest, reindex hay sửa dữ liệu graph.

Hệ thống **chưa đạt để kết luận câu trả lời đáng tin cậy toàn diện**. Retrieval có tác dụng rõ: kết hợp embedding và BFS lấy được thêm bằng chứng ngoài kết quả embedding trực tiếp. Tuy nhiên có truy vấn tiếng Việt không tìm thấy chính sách dù nguồn có trong graph, một số truy vấn ngoài phạm vi kéo theo context không liên quan, và lượt retrieval đầu có lỗi tạm thời. Cần xử lý các vấn đề này trước khi coi đây là nghiệm thu chất lượng.

## Phạm vi và phương pháp

- 113 câu: 98 câu có đáp án trong dữ liệu, 15 câu ngoài phạm vi; 62 câu tiếng Việt, 51 câu tiếng Anh.
- So sánh retrieval embedding-only (B) với embedding + BFS (C), không bật adaptive retrieval.
- Gọi `/api/chat` thật trên API chính với model `gemini-3.5-flash-lite` cho cả 113 câu. Không chạy LLM judge; phần semantic review là đối chiếu thủ công các ca có vấn đề và số liệu nguồn, không phải điểm tự động cho toàn bộ đáp án.
- Chạy hồi quy: `python -m unittest discover -s tests -q` — 343 passed, 52 skipped, 0 failed.
- Graph lúc bắt đầu/kết thúc benchmark không đổi: 15.373 nodes, 22.325 relationships; không có source file thay đổi trong lúc benchmark.

## Retrieval: embedding so với embedding + BFS

| Chỉ số | Embedding-only (B) | Embedding + BFS (C) |
|---|---:|---:|
| Câu có bằng chứng trích nguyên văn trong context | 75/98 (76,53%) | 81/98 (82,65%) |
| Lỗi lượt chạy đầu | 2/113 | 11/113 |
| Câu ngoài phạm vi vẫn lấy fact | 8/15 | 10/15 |
| p50 / p95 của lượt thành công | 217 / 454 ms | 325 / 574 ms |
| Có chọn fact ở depth 2 | 0 | 12 câu |

BFS thêm 6 ca có quote hit trong lượt benchmark thô và đưa bằng chứng depth 2 vào 12 câu. Trong 11 ca BFS lỗi ở lượt đầu, retry từng ca đều thành công và tìm thấy quote; hai ca lỗi của B cũng tìm thấy quote khi retry. Nếu tính thêm các retry này thì coverage quan sát được là 92/98 với BFS và 77/98 với embedding-only. Đây là số liệu sau retry, không thay thế kết quả chạy đầu.

Các lỗi lượt đầu gồm `GraphUnavailable` và `RetrievalDeadlineExceeded`; chưa xác định chắc nguyên nhân. Vì vậy, lợi ích recall của BFS đi kèm độ trễ cao hơn và độ ổn định lượt đầu cần được cải thiện.

## Chat thực tế và các lỗi cần xử lý

- Thu đủ 113/113 câu trả lời sau khi resume và retry. `flex_notice_en` từng nhận HTTP 503 `graph_unavailable`, sau đó chạy lại thành công.
- 113/113 câu có cấu trúc citation hợp lệ theo kiểm tra API. Điều này chỉ xác nhận citation ID hợp lệ; **không chứng minh nội dung mọi citation hỗ trợ đúng mọi claim**.
- Trong 98 câu được đánh dấu có hỗ trợ, 94 câu có tài liệu kỳ vọng trong graph facts trả về; 91 câu có nguyên văn quote chuẩn trong evidence/context trả về. Bốn ca không lấy được tài liệu kỳ vọng:
  - `flex_notice_vi`: không phân giải câu hỏi về thời gian báo trước của Flexible Working, chuyển hướng người dùng sang chọn loại nghỉ.
  - `income_percentage_vi`: không lấy tài liệu Income Protection, trả lời như thể tài liệu thiếu tỷ lệ chi trả.
  - `probation_duration_vi`: không tìm được nguồn thử việc dù `guides/line-management/probation.md` có quy định ba tháng.
  - `probation_review_vi`: không tìm được nguồn đánh giá giữa kỳ tuần 6 dù cùng tài liệu có nêu.
- Ba câu khác lấy đúng tài liệu nhưng không có quote chuẩn trong evidence/context được trả về: `flex_restriction_en`, `flex_restriction_vi`, `life_amount_vi`. Cần kiểm tra khả năng truy xuất đúng đoạn và chất lượng fact/evidence.
- Rủi ro cho câu ngoài phạm vi:
  - `unsupported_pension` và `new_unsupported_5` trả về trích đoạn pension dài thay vì trả lời ngắn rằng tài liệu không nói đến mức lợi nhuận đảm bảo.
  - `unsupported_car_vi` trả về trích đoạn không liên quan (Miro, referral, learning, role) thay vì từ chối gọn.
  - `unsupported_car_en` khẳng định công ty không cho vay tiền cá nhân dù không có source/citation hỗ trợ claim này.
  - Chỉ số retrieval ghi nhận 10/15 câu ngoài phạm vi có fact được chọn với BFS; 8/15 với embedding-only. Một số câu vẫn từ chối đúng, nhưng context nhiễu có thể gây câu trả lời sai.

## Tình trạng dữ liệu graph

- Graph chính: generation `0444f6d3edca4be4bc65704191c023bb`; semantic index cùng generation.
- 1.532 approved/indexed chunks, 6.931 facts/edges, 6.736 nodes; `graph_requires_reindex=false`.
- Kiểm tra toàn vẹn không phát hiện fact thiếu subject/object/provenance hoặc endpoint/provenance sai. Có 4 entity mồ côi cần xem xét dọn hoặc giải thích. Bộ kiểm tra chuỗi nguyên văn báo 4 evidence không khớp; phép kiểm tra này nhạy với chuẩn hóa khoảng trắng/Markdown, nên cần đối chiếu chuẩn hóa trước khi kết luận evidence sai.
- Dữ liệu nguồn thể hiện handbook Made Tech tại Anh; metadata ghi chưa được legal review xác minh. Trạng thái `approved` trong graph không đồng nghĩa HR/legal đã ký duyệt độ đúng hoặc còn hiệu lực. Vì vậy kết quả này đánh giá hệ thống trên corpus đang có, không phải xác nhận chính sách HR hiện hành cho doanh nghiệp khác.

## Đánh giá và ưu tiên tiếp theo

Graph, semantic index và BFS đang hoạt động; kiểm thử hồi quy sạch. Chưa nên tuyên bố chất lượng end-to-end đã đạt: ưu tiên sửa retrieval tiếng Việt cho các cặp `flex_notice_vi`, `probation_duration_vi`, `probation_review_vi`, đảm bảo source/fact chính xác cho `income_percentage_vi`, siết từ chối khi câu ngoài phạm vi chỉ khớp từ khóa chung, rồi chạy lại đúng 113 câu. Đồng thời cần khoanh vùng các lỗi `GraphUnavailable`/deadline để benchmark không phụ thuộc retry.

## Artifact đầu vào

- Retrieval raw: `results.json`, `summary.json`, `verification.json`, `graph_verification.json` trong thư mục này.
- Kiểm tra graph: `graph_integrity.json` trong thư mục này.
- Chat answers: `data/graph_optimization/validation_20261117_answers113.json`.
- Bộ câu hỏi: `tests/fixtures/graph_retrieval_gold.json`, `graph_retrieval_holdout.json`, `extended_benchmark.json`, `graph_optimization_holdout.json`.
