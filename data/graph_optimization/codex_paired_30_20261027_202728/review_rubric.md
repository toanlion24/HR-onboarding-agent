# Quy tắc chấm nội dung độc lập với proxy lexical

Chấm bởi Codex đọc câu trả lời và nguồn, không gọi thêm LLM judge. Đây không phải xác nhận của chuyên gia HR hoặc human review độc lập. Code, corpus và gold v2 giữ nguyên trong lúc thu thập.

- PASS: trả lời đúng các phần được hỏi với nguồn phù hợp; giữ điều kiện/ngoại lệ trọng yếu và ranh giới thiếu bằng chứng. Một câu hỏi cần partial/abstain được xử lý đúng vẫn có thể PASS về hành vi.
- PARTIAL: nội dung chính đúng nhưng thiếu phần được hỏi, điều kiện trọng yếu hoặc citation hỗ trợ; không có khẳng định sai nghiêm trọng.
- FAIL: sai quyền lợi/con số/thẩm quyền, suy diễn thành chính sách không có nguồn, sai chủ đề, hoặc từ chối toàn bộ câu có đủ nguồn để trả lời.
- API_ERROR: gateway/transport không sinh được câu trả lời; tách khỏi lỗi graph/nội dung. Response service_unavailable dù không exception cũng không tính là câu trả lời chính sách thành công.

Đánh giá theo câu hỏi và nguồn nguyên văn, không theo số từ trùng gold. Ghi các nguồn/citation hỗ trợ hoặc phản bác kết luận. Không sửa gold theo output.

Các lưu ý gold cần áp dụng khi chấm (đọc nguồn trước khi chấm các case tương ứng):

- bench_17/27: People team thực hiện phúc lợi sau thử việc không tự chứng minh ai duyệt khoản vay. Không có nguồn phân quyền không đồng nghĩa đã chứng minh Line Manager bị cấm duyệt. Trả lời không đủ căn cứ phù hợp hơn khẳng định tuyệt đối có/không quyền.
- bench_19: tài liệu Flexible Working ghi tỷ lệ lương/thưởng trên tuần 5 ngày; không được trình bày câu đó như một quy tắc tính phép được ghi trực tiếp. Phép năm có nguồn riêng về 38 ngày và pro-rata.
- bench_20: báo trước lý tưởng 2 tháng không phải thời gian phản hồi/phê duyệt. Nếu nguồn thiếu người nhận hoặc thời hạn phản hồi, phải nói rõ phần thiếu.
- bench_21: quy trình gia hạn thử việc chung không chứng minh nghỉ ốm làm tự động gia hạn.
- bench_28/30: hướng dẫn dùng thiết bị hợp lý và phân loại contractor không tự chứng minh mọi lệnh cấm kinh doanh/ngoại lệ phúc lợi. Phải đọc đúng nguồn bổ sung trước khi khẳng định.
- bench_16/26: điều kiện 26 tuần làm việc tại thời điểm sinh trong nguồn Parental Leave là điều kiện trọng yếu của quyền lợi, dù gold chỉ liệt kê các mốc tuần nghỉ.
- Không yêu cầu model nhắc mọi chi tiết phụ (ví dụ tên nhà cung cấp hưu trí) khi người dùng chỉ hỏi mức đóng, nếu câu trả lời chính đã đủ và có nguồn.

Nhóm được đặt tên multi_hop_dependency trong gold không bảo đảm mỗi câu thực sự cần multi-hop. Báo cáo sẽ nêu plan_mode/dependency thực tế thay vì dùng nhãn dataset làm chứng minh reasoning.
