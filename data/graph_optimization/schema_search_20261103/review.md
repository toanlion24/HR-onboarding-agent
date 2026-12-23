# Review thay đổi search — 03/11/2026

## Sửa và regression test

- Wrong-policy facet không đủ để nhận candidate hoặc dừng BFS. Bỏ ngoại lệ evidence dưới 15 ký tự.
- Fact bị loại và document_passage không tạo frontier. Giữ Value/hub guard.
- Không ghép approval Cycle to Work với điều kiện Season Ticket Loan; Role/MANAGED_BY không tự là thẩm quyền duyệt.
- Giữ context cùng policy, điều kiện và nguồn nguyên văn; fallback sàng lọc facet riêng. Context mất facet thì coverage cuối là unverified/missing.
- Deadline lấy min, adapter nhận remaining timeout; bounded read không dùng managed retry loop.
- Cache phản ánh fetch limit, scope/date/generation/status. Test gọi traversal thật để kiểm cache hit/cách ly.
- Snapshot adapter chia sẻ ranking/linking production. Test thay Document.status/version/date trong RAM xác nhận loại nguồn và file không đổi.
- Integration có fixture và expected IDs thật, không PASS rỗng; thiếu đích test được báo NOT RUN.
- Benchmark dùng câu hỏi gốc, không oracle plan; citation/evidence so khớp thực; gold rỗng không được tự 100%.

## Giới hạn chưa đóng

1. Policy matching/coverage vẫn là heuristic; chưa bao phủ mọi diễn đạt tiếng Việt, chưa phải entailment checker.
2. Development recall baseline 81,03%, candidate 79,31%. Chưa chứng minh tăng recall tổng thể. Ca nghỉ trên hai tuần chưa xác định loại nghỉ vẫn mất nguồn; không sửa graph hoặc nhét đáp án vào query để ép điểm.
3. Chưa chạy live Neo4j integration, PROFILE hub query hoặc model answer review. Docker engine không hoạt động lúc kiểm tra. Snapshot latency không đại diện latency Neo4j.
4. Transaction timeout không bao trùm kết nối/planner/generation. Cần xác nhận timeout/error mapping trên phiên bản server thực tế.
5. Direct plan vẫn về legacy trong service như trước. Benchmark ghi rõ component, không tự gọi là end-to-end.
6. Path depth 2 có Fact trong context chưa chứng minh suy luận bắc cầu đúng. Cần review chuỗi bằng chứng trước khi công bố chất lượng reasoning.

## Quyết định

Suite cuối: **193 passed, 50 skipped, 0 failed**, 13 warnings, 29 subtests, 34,79 giây; log `completed_tests.log`. Tăng 20 test pass so với suite trước lượt sửa. Hai cờ runtime quan sát được đều false; không ghi lại .env. Snapshot file giữ cùng SHA-256; tám tài liệu tham chiếu giữ cùng text hash với gold (chuẩn hóa newline như builder gốc).

Hoàn tất sửa search và kiểm thử offline trong phạm vi graph bất biến. Giữ cờ hiện hành; chưa bật BFS production. Chưa có bằng chứng yêu cầu sửa Fact hay thêm cạnh graph. Phần xác minh còn lại phụ thuộc Neo4j test và đánh giá câu trả lời thật.
