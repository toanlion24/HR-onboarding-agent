# Smoke 5 câu qua Neo4j và LLM thật — 27/10/2026

Kết quả: 5/5 lượt nhận được câu trả lời; cả 5 đạt kiểm tra nội dung/citation trong phạm vi câu hỏi đã chạy. Đây là đánh giá đọc trực tiếp câu trả lời và nguồn, không phải kết luận độ chính xác 100% của dự án.

Chạy bằng service Python hiện tại trong một process riêng của container, dùng Neo4j và gateway thật, không gọi qua HTTP route/frontend. Multi-hop chỉ được bật trong process kiểm thử; không sửa .env, không restart hoặc đổi cấu hình service đang chạy. Khởi tạo clients trực tiếp, bỏ bước ensure_schema để không ghi schema/graph.

## Kết quả từng câu

| Case | Nội dung cần kiểm tra | Kết quả đọc nguồn | Thời gian |
|---|---|---|---:|
| 1 — đơn | Ngân sách Work Ready | PASS: £250 từ ngày đầu; nêu mục đích thiết bị và điều kiện DSE/iHASCO. [1], [2], [3] hỗ trợ trực tiếp. | 12,689 giây |
| 2 — nhiều ý | Hạn mức Work Ready và Cycle to Work | PASS với phạm vi hỏi hạn mức: £250 và £2500, không cộng hai khoản; lấy đúng hai tài liệu. Không coi câu trả lời này là giải thích đủ mọi điều kiện sử dụng. | 14,739 giây |
| 3 — điều kiện | Đang thử việc có được vay vé mùa? | PASS: chưa đáp ứng điều kiện hoàn thành thử việc; nêu đúng hạn mức một tháng lương thực nhận. | 13,086 giây |
| 4 — thiếu một phần nguồn | Điều kiện khoản vay và ai duyệt? | PASS: hoàn thành thử việc + cung cấp biên lai; thừa nhận chưa có thông tin người phê duyệt và hướng hỏi HR, không gán quản lý thử việc thành người duyệt khoản vay. | 11,573 giây |
| 5 — nối tiếp | “Vậy tối đa được vay bao nhiêu?” sau case 4 | PASS: hiểu đang nói khoản vay vé mùa và trả lời một tháng lương ròng, có nguồn lượt hiện tại. | 28,290 giây |

Nguồn đối chiếu: benefits/work_ready.md; benefits/cycle_to_work_scheme.md; benefits/season_ticket_loan.md. Những đoạn được cite có trong sources và context thực sự đưa cho model. Các answer_checks đều rỗng. Chấm nội dung dựa trên câu trả lời cuối, không lấy checks rỗng làm chứng minh tự động.

Tất cả câu trả lời cuối ghi provider Gemini; không có lượt nào kết thúc bằng exception hoặc phản hồi unavailable. Không có fallback trích đoạn ở 5 câu này. Không suy ra provider luôn khả dụng hoặc Groq failover đã được kiểm thử từ smoke này.

## Điểm cần ghi nhận

- Thời gian trung bình 16,075 giây/lượt, nhanh nhất 11,573 và chậm nhất 28,290 giây. Đã chạy được nhưng chưa thể gọi là phản hồi nhanh. Các lượt có thể có nhiều bước model; không đồng nhất 5 câu trả lời với 5 API calls.
- Coverage trace có false negative: case 2 ghi Cycle to Work unverified dù context có £2500 và câu trả lời cite đúng; case 4 ghi eligibility unverified dù có đoạn hoàn thành thử việc. Đây là hạn chế của bộ lọc topic/facet trên query Việt và nguồn Anh, có thể gây search mở rộng thừa. Câu trả lời cuối trong hai case vẫn đúng; không dùng missing_requirements hiện tại làm ground truth hoặc thước đo coverage chuẩn.
- Planner ở hai câu phức hợp đều trả decomposed, các requirements độc lập. Smoke này kiểm tra multi-intent, điều kiện, thiếu nguồn và hội thoại; chưa chứng minh iterative reasoning có dependency thật hoạt động trên toàn hệ thống.
- Chưa đánh giá concurrency, p95 ổn định, tình huống API lỗi hoặc độ chính xác trên 30 câu gold v2. Không dùng p95 từ 5 mẫu này để cam kết SLA.

## Tính toàn vẹn

GraphState trước và sau đều revision 17, cùng generation; trường graph_generation_revision_unchanged=true trong answers.json. Đây là kiểm tra trạng thái phiên bản, không phải so sánh hash toàn bộ node/relationship.

## Artifact

- answers.json: câu hỏi, history được gửi, toàn bộ câu trả lời, sources và trace.
- run_codex_smoke_5.py ở thư mục cha: script chạy live, có checkpoint từng case.

Bước tiếp theo có thể chạy paired benchmark trên gold v2 và chấm nội dung, nhưng chưa chạy trong lượt smoke này. Khi đánh giá phải tách kết quả đọc nội dung khỏi metric lexical/coverage trace.
