# Sửa lịch sử hội thoại và giao diện cache

Đã restart service hr-agent để triển khai. Không sửa graph hoặc tài liệu nguồn.

## Nguyên nhân và thay đổi

- Ảnh người dùng có lời chào và nhãn strategy của JavaScript cũ. HTML hiện trả
  Cache-Control no-store, URL script có hash nội dung, static assets phải revalidate.
- Lần trước lịch sử chỉ ở bộ nhớ trang. Nay sessionStorage giữ transcript 40 tin và
  8 tin gần nhất làm ngữ cảnh trong tab, có nút “Cuộc trò chuyện mới”. F5 không mất
  cuộc trò chuyện đã lưu. Không phải kho lưu hội thoại vĩnh viễn hoặc tài khoản nhiều phiên.
- Không thể phục hồi các tin nhắn do bản JavaScript cũ chưa từng lưu.
- Khả năng hỗ trợ có thêm các cách hỏi như “Bạn có thể giúp mình làm những gì”.
  Đường capabilities dùng LLM, không tìm graph hoặc yêu cầu bằng chứng cho việc giới thiệu trợ lý.
- Phản ứng ngắn “ơ/ủa/hả” dùng LLM cùng history, không đi graph search.
- Chỉ lưu final answer và thông tin nguồn hiển thị; không lưu answer_trace/raw model output
  trong sessionStorage. Dữ liệu hội thoại ở trình duyệt vẫn cần được người dùng bảo vệ.
- API tiếp tục chỉ chấp nhận history role user/assistant có giới hạn; không có lịch sử
  chung toàn bộ người dùng. Câu hỏi chính sách vẫn tra graph và kiểm tra nguồn.

## Kiểm chứng

- Python: 140 tests, 94 passed, 46 skipped, 0 failed.
  [Log](../conversation_history_tests_20261026.log).
- Node: 2 test UI đạt. Mô phỏng reload giữ transcript và gửi history vào request kế;
  “Cuộc trò chuyện mới” xóa ngữ cảnh. Kiểm tra raw debug output không bị lưu.
  Lệnh: `node --test tests/test_chat_frontend.cjs`.
- 3 request model thật theo đúng chuỗi ảnh: chào bạn → hỏi khả năng → ơ.
  Cả ba strategy=conversation, không trả thông báo thiếu bằng chứng.
  [live_smoke.json](live_smoke.json).
- HTTP HTML/script đã kiểm tra cache headers và query hash mới.

Refresh trang một lần để tải bản mới. Các lượt tiếp theo trong cùng tab tự giữ lịch sử.
