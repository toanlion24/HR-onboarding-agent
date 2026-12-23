# Đo latency live GraphSearch và chat — 03/11/2026

## Cách đo

- Gọi HTTP thật tới app đang chạy tại `127.0.0.1:8060`.
- 5 câu hỏi tuần tự. Mỗi câu gọi `GET /api/graph/search`; sau đó gọi `POST /api/chat`.
- Ghi thời gian HTTP phía client và các trường `execution_ms`, `graph_ms`, `llm_ms` từ response nếu có.
- Không thay đổi graph, `.env` hoặc cấu hình trong lúc đo. Runtime hiện có `GRAPH_BFS_ENABLED=true` (mặc định trong code do `.env` không khai báo biến này).

## Kết quả

### GraphSearch trực tiếp

| Mẫu | HTTP client | execution_ms trong app | Facts |
|---|---:|---:|---:|
| Grade pension 9–10 | 1321.91 ms | 936.53 ms | 15 |
| Giờ làm dồn | 434.40 ms | 383.67 ms | 15 |
| Đăng ký phép trên HiBob | 354.02 ms | 324.18 ms | 15 |
| Báo trước khi đổi lịch làm linh hoạt | 341.22 ms | 301.47 ms | 13 |
| Lợi nhuận pension 30% | 338.65 ms | 312.50 ms | 15 |

Median của 5 lượt: **354.02 ms client / 324.18 ms app**. Lượt đầu cao hơn đáng kể; 4 lượt sau khoảng 338–434 ms client. Mẫu nhỏ, không phải p95 chính thức.

### Chat đầy đủ

| Câu hỏi | Tổng app | graph_ms | llm_ms | Kết quả provider |
|---|---:|---:|---:|---|
| Pension đối ứng Grade 9–10 | 4201.47 ms | 751.46 ms | 3418.00 ms | Gemini, 1 attempt, không fallback |
| Flexible Working / giờ làm dồn | 2055.72 ms | 316.11 ms | 1737.03 ms | Gemini, 1 attempt, không fallback |
| Phép đã duyệt được đăng ký ở đâu | 1262.64 ms | 396.40 ms | 861.51 ms | Gemini, 1 attempt, không fallback |
| Báo trước khi đổi lịch làm linh hoạt | 15.61 ms HTTP | — | — | Không gọi model |
| Pension có bảo đảm lãi 30% không | 38789.91 ms | 224.51 ms | 38557.22 ms | Gemini, 1 attempt, không fallback |

Trong 4 lượt gọi Gemini, 3 lượt hoàn tất trong **0.86–3.42 giây**; một lượt mất **38.56 giây**. Mẫu 4 lượt quá nhỏ để ước lượng p95 ổn định, nhưng đủ cho thấy có long-tail latency ở provider. Ở các lượt chat này, model chiếm phần lớn thời gian hơn retrieval.

## Vấn đề chất lượng phát hiện cùng lúc

1. Câu “Đề nghị thay đổi lịch làm việc linh hoạt nên báo trước bao lâu?” bị bộ query guidance hiểu thành câu hỏi về loại nghỉ phép và trả lời câu hỏi làm rõ sau 15.61 ms. Gọi thẳng GraphSearch cùng câu hỏi lấy 13 Facts trong 301.47 ms. Đây là lỗi định tuyến, không phải do Graph không có dữ liệu.
2. Câu hỏi về hệ thống đăng ký nghỉ phép được chat trả lời chưa thấy thông tin, dù gold case yêu cầu evidence về HiBob. Đây là retrieval/answer miss đã biết từ benchmark.
3. Câu hỏi pension bảo đảm lợi nhuận 30% mất 38.79 giây. Sau kiểm tra, câu trả lời chuyển sang `verified_source_excerpt` và trích đoạn Life Insurance không giải đáp yêu cầu đầu tư. Cần sửa xử lý trường hợp unsupported/near-domain để không trả nguồn lạc đề.

## Kết luận

- GraphSearch warm có median khoảng **0.32 giây trong app**, nên không phải toàn bộ độ chậm của chat.
- Với câu thường, thời gian gọi Gemini chiếm phần lớn; một câu có long-tail gần 39 giây.
- BFS đang bật ở app thực tế; benchmark A/B trước cho thấy candidate BFS không tăng quote recall và làm tăng latency. Kết quả này nên được xem lại trước khi quyết định giữ cờ bật.
- Việc tối ưu tiếp nên ưu tiên provider timeout/long-tail, định tuyến câu hỏi “đề nghị” để không nhầm “nghỉ”, và fallback cho câu không có đủ evidence.

Đây là phép đo mẫu nhỏ, không phải benchmark tải hoặc p95 production.
