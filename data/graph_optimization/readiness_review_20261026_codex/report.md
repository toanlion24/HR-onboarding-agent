# Review mức sẵn sàng — 26/10/2026

**Kết luận: CHƯA ĐẠT tiêu chí nghiệm thu đã chốt (45/50 PASS và 9/10 nhóm đặc biệt).**
Hệ thống hoạt động và có thể demo giới hạn; không có bằng chứng đủ để chứng nhận độ đúng
toàn graph hoặc mọi cuộc hội thoại. Lượt này chỉ review, chạy test và đọc Neo4j;
không gọi API LLM, không sửa production, graph hoặc dữ liệu nguồn.

## Các phát hiện ưu tiên

### P1 — Nhánh dialogue resolution có thể đưa claim chính sách ra ngoài mà không có evidence

Vị trí: `app/rag/conversation.py:46–67`, `app/rag/service.py:269`.

`parse_resolution` chặn số/citation trong reply, nhưng vẫn nhận một câu khẳng định điều kiện
hưởng quyền lợi bằng chữ. `_resolution_response` trả reply trực tiếp với `sources=[]`,
không tra graph hoặc chạy policy answer checks. Prompt yêu cầu planner không trả chính sách
không phải ràng buộc được code thực thi.

Probe model mock trả action=clarify cùng câu:
“Nhân viên chưa qua thử việc vẫn được vay. Bạn muốn đăng ký không?”
Service trả nguyên câu, số lần gọi search là 0. Đây là kiểm tra đối kháng cục bộ,
**không phải một hallucination đã quan sát từ API thật**. Tuy nhiên nó chứng minh đường
trả lời mới không giữ được bất biến policy claims phải có evidence.

Hướng xử lý có giới hạn: planner chỉ quyết định intent/query/dữ kiện còn thiếu;
không cho reply tự do trở thành đáp án chính sách. Lời làm rõ/repair phải không xác nhận
quyền lợi; mọi câu có claim chính sách đi qua nguồn hiện tại và cùng kiểm tra như policy route.

### P1 — Đổi GBP thành “đồng” có thể lọt kiểm tra tiền tệ

Vị trí: `app/rag/answer_checks.py:82–89`.

Với nguồn “Work Ready allowance is £250.”:
- “Ngân sách Work Ready là 250 VND [1].” bị chặn `unsupported_currency`.
- “Ngân sách Work Ready là 250 đồng [1].” trả issues rỗng.

Hàm nhận mã tiền tệ và một số ký hiệu, chưa nhận tên tiền tệ tự nhiên tiếng Việt.
Đây là số tiền/đơn vị sai nhưng gate không phát hiện, không phải vấn đề đổi model.
Chuẩn hóa tên tiền tệ có ngữ cảnh, giữ amount–currency cùng nhau; cần test cả các cách
diễn đạt tương đương và trường hợp “đồng” không mang nghĩa tiền.

### P2 — Luồng hỏi lại còn hardcode chính sách và số tiền không trích nguồn

Vị trí: `app/rag/query_guidance.py:34–78`, `app/rag/service.py:143`.

Các câu vay tiền chung/ngân sách thiết bị được trả lời ngay bằng template có Season Ticket
Loan, Work Ready £250, TechScheme £2000, Cycle £2500 nhưng `sources=[]`.
Khẳng định “không có chương trình vay tiền mặt tự do” cũng không được chứng minh từ nguồn.
Đây là một lý do case 46/48 chưa thể PASS theo tiêu chí citation hiện tại, đồng thời các
giá trị sẽ không tự cập nhật nếu graph/tài liệu thay đổi.

Hướng xử lý: chỉ hỏi mục đích khi chưa tra; nếu nêu số tiền/điều kiện thì lấy từ graph và dẫn nguồn.

### P2 — Nhãn nghiệm thu chưa được hiệu chuẩn nhất quán

Báo cáo mới nhất lưu 40 PASS, 10 PARTIAL, 0 FAIL nhưng một số quyết định chưa theo cùng
chuẩn với lượt trước:
- Case 44 chỉ quote Finishing probation, không trả lời về company car: nhãn PARTIAL thiếu căn cứ,
  phải đánh dấu không trả lời/FAIL theo quy tắc đã dùng cho excerpt lạc đề.
- Case 46/48 gần như giữ nguyên output không citation nhưng được nâng PARTIAL → PASS.
- Case 36 thiếu DSE theo gold, phần excluded items không có citation riêng.
- Case 50 chưa hỏi trạng thái thử việc theo required_points nhưng được tính PASS.

Không sửa raw response, gold hoặc điểm lịch sử trong lượt này. Ngay cả dùng con số 40/50
theo báo cáo, hệ thống vẫn chưa chạm 45/50 và nhóm đặc biệt 7/10 vẫn chưa chạm 9/10.
Không nên dùng 80% như điểm đã được xác nhận độc lập hoặc một điểm chất lượng toàn dự án.

## Kết quả kiểm chứng hiện tại

| Hạng mục | Quan sát | Giới hạn |
|---|---|---|
| Runtime | API healthy; Neo4j primary, scope hr-onboarding-agent, revision 17 | Health không đo độ đúng câu trả lời |
| Toàn vẹn graph | Không thiếu subject/object/chunk; không có cạnh nối sang scope khác trong các query đã chạy | Cấu trúc hợp lệ không chứng minh đúng ngữ nghĩa |
| Retrieval, 113 câu/98 supported | Doc Hit@15: 97/98 = 98,98%; Evidence Hit@15: 84/98 = 85,71% | Tập đã dùng phát triển; đánh giá GraphSearch, không gọi model |
| Quote trong context | 96/98 = 97,96% | Chỉ string match, không bảo đảm đủ mọi điều kiện/câu trả lời |
| Python tests | 146 tổng: 100 passed, 46 skipped, 0 failed | Skipped là tích hợp chưa chạy trong suite mặc định |
| UI history tests | 2 passed | Kiểm tra lưu/restore/gửi history, không phải đánh giá hiểu ngôn ngữ |
| Nghiệm thu câu trả lời mới nhất | Báo cáo 40/50, special 7/10 | Chưa đạt và còn tranh luận nhãn; code dialogue mới hơn lượt đo này |
| Hội thoại mới | Artifact có smoke 3 lượt onboarding/complaint/clarification | Không thay thế nghiệm thu 50 câu hoặc kiểm định mọi cách nói tự nhiên |

Graph giữ fingerprint `57feea083cb4b99462a0c59326ad44b91d63b9936d2691f28ee5d7cac92188cc`.
Tổng review_status hiện có: type_checked 5972, approved cũ 697, source_text 207,
quarantined 33, reviewed_source 15, repaired 5, split_primary 1, split_condition 1.
Các nhãn type_checked/approved không tự chứng minh semantic precision.

## Điểm dừng và phần cần chốt

Không cần mở vòng rà hết 736 hoặc 6931 facts. Để đạt nghiệm thu đã chọn:
1. Chặn đường planner reply bỏ qua evidence; nhận đúng currency tiếng Việt.
2. Làm rõ cách xử lý clarification có policy claims/citation và thống nhất nhãn review.
3. Đánh giá phiên bản đã sửa theo cùng tiêu chí; không tăng điểm từ smoke/unit test.

Không cần đổi API/model hoặc reindex toàn graph chỉ để xử lý các phát hiện trên.
Nếu chọn dừng ở demo, công bố giới hạn và kết quả chưa đạt; không ghi “đã nghiệm thu đạt”.

## Bằng chứng

- [probes.py](probes.py), [probes.json](probes.json): tái hiện không gọi LLM.
- [graph_checks.json](graph_checks.json): cấu trúc/trạng thái graph, chỉ đọc.
- [retrieval.json](retrieval.json): benchmark code hiện tại, không ghi graph.
- [tests.log](tests.log), [frontend_tests.log](frontend_tests.log).
- [verification.json](verification.json): hash code và artifacts đã review.
