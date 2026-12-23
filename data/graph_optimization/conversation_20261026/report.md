# Hội thoại tự nhiên và ngữ cảnh nhiều lượt

Đã triển khai bằng restart service `hr-agent`. Graph vẫn revision 17, không reindex.

- Lời chào/cảm ơn/tạm biệt/hỏi thăm được LLM đáp tự nhiên, không gọi graph search
  hoặc yêu cầu citation cho nội dung giao tiếp này. Chỉ nhận các lời giao tiếp thuần túy;
  câu có lời chào kèm câu hỏi chính sách vẫn đi qua luồng tra cứu.
- Frontend gửi tối đa 8 tin nhắn gần nhất, mỗi tin tối đa 2.000 ký tự. Backend chỉ nhận
  role user/assistant, không nhận system. Không có lịch sử chung giữa người dùng hay lưu
  hội thoại vào Neo4j; reload trang bắt đầu lại phiên.
- Câu hỏi nối tiếp được bổ sung chủ đề từ câu hỏi trước của người dùng khi phù hợp.
  Không dùng câu trả lời cũ của assistant làm evidence. Chủ đề mới được nêu rõ không bị
  thay bằng chủ đề trước. Đây là resolver heuristic, không bảo đảm hiểu mọi tham chiếu.
- LLM có lịch sử để diễn đạt tự nhiên; các policy claims và citation vẫn phải dựa trên
  nguồn mới ở lượt hiện tại. Các bộ kiểm tra số liệu/fallback không bị nới.
- Giao diện không hiển thị nhãn GRAPH cho lời chào. Lời giới thiệu đầu trang ngắn gọn hơn.

## Kiểm tra

- Unit suite: 138 tests, 92 passed, 46 skipped, 0 failed.
  Log: [conversation_tests_20261026.log](../conversation_tests_20261026.log).
- 6 test mới: greeting không gọi graph; greeting kèm policy không bị bỏ qua;
  history giới hạn/không system; follow-up giữ chủ đề nhưng không dùng fact assistant cũ;
  câu mới không bị chủ đề cũ lấn; API tương thích single-turn.
- 3 request thật sau restart, xem [live_smoke.json](live_smoke.json):
  1. “chào bạn” → “Chào bạn! Mình có thể hỗ trợ gì cho bạn hôm nay nào?”
  2. Hỏi Season Ticket Loan → trả lời có nguồn.
  3. “Còn đang thử việc thì sao?” → hiểu vẫn là khoản vay, trả đúng chỉ áp dụng sau thử việc.

Đây là smoke test hội thoại, không phải lượt nghiệm thu 50 câu mới. Không thay điểm lịch sử.
Refresh trình duyệt để nạp JavaScript có hỗ trợ history.
