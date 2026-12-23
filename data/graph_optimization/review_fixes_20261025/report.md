# Sửa bộ chấm, rà cạnh và sửa fallback/bộ lọc — bản local

Đã sửa code và tạo hồ sơ review. **Chưa restart/rebuild/deploy ứng dụng, chưa cập
nhật graph chính**, theo giới hạn của lượt này. Container đang chạy vẫn dùng code
đã import trước sửa; thay file bind mount không đồng nghĩa Python tự reload.

## 1. Bộ chấm

- Loại bỏ auto-pass dựa trên fallback, keyword hoặc khớp số khỏi hai entry point
  `scripts.expert_judge` và `scripts.judge_answers`.
- Dùng một protocol chung, tách diagnostics citation khỏi kết luận ngữ nghĩa.
  Case chưa được review có `answer_correct=null`, không được ngầm tính pass/fail.
- Nhận xét trực tiếp phải ghi reviewer, lý do, verdict và các tiêu chí riêng.
  Hash khóa raw answers, fixtures và nguồn; input đổi thì từ chối dùng điểm cũ.
- Báo riêng coverage review; không công bố accuracy toàn hệ thống từ một phần mẫu.
- Renderer hiển thị **PENDING**, không biến các giá trị chưa chấm thành FAIL.

Bản 113/113 cũ đã được đánh dấu `withdrawn_unvalidated_heuristic` tại đường dẫn
báo cáo cũ. Bản nguyên trạng giữ trong
[legacy_comprehensive_evaluation_report.json](legacy_comprehensive_evaluation_report.json).
Không sửa raw responses đã thu.

Đã chấm lại trực tiếp **2 case lỗi rõ trong 113 response lịch sử**: cả hai không
trả lời đủ câu hỏi. 111 case còn lại vẫn pending, không suy thành accuracy 0% hay
100% cho toàn hệ thống. Đây là kết quả của response cũ, không phải câu trả lời đã
chạy qua bản code local mới.

Xem [answer_review_report.json](answer_review_report.json),
[answer_decisions.json](answer_decisions.json), [bản phân tích](detailed_analysis.txt).

## 2. Rà các cạnh vừa được duyệt

- Quét đủ **736 fact** có nhãn duyệt tự động/cần review và xuất nguyên văn ngữ cảnh,
  hash ràng buộc từng record, metadata và cờ ưu tiên.
- Rà trực tiếp **17 record**: **3 fail, 12 partial, 2 pass**.
- Bản nháp đề xuất 3 cạnh cách ly, 12 cạnh sửa, 2 cạnh giữ. **719 cạnh chưa được
  chấm trực tiếp**. Cờ tự động không thay thế đánh giá ngữ nghĩa.
- Script migration tự động cũ đã đổi thành entry point xuất queue chỉ đọc, không
  còn tự đổi predicate rồi gán approved hoặc ghi ngay khi import.
- Trong code trả lời local, `review_status=approved` cũ không còn làm triple được
  tin như đã chấm trực tiếp; model phải dựa vào nguyên văn nguồn/ngữ cảnh.

Không áp dụng các đề xuất lên Neo4j. Các fact và status production được giữ nguyên.
Xem [queue đầy đủ](approved_facts_queue.json), [bản nháp quyết định](graph_review_draft.json).

## 3. Fallback

- Xem xét tất cả hit và các đoạn trong chunk context; không cắt cứng hai fact đầu.
- Chọn đoạn theo câu hỏi, ưu tiên yêu cầu thời lượng/công cụ/mục đích khi phù hợp;
  giữ nguyên đoạn, điều kiện và citation ID của nguồn ban đầu.
- Giữ coherence tài liệu cho câu hỏi một chủ đề, tránh ghép ngẫu nhiên đoạn ngoài
  chủ đề vào kết quả. Loại trùng nguyên đoạn.
- API nguồn có thêm `chunk_context` để kiểm tra được excerpt lấy từ cùng chunk.

Replay trên raw retrieval của hai case lỗi cũ:

| Case | Kết quả local |
|---|---|
| `new_one_to_one_minimum` | Có đúng `1 hour per month`, còn điều kiện direct report |
| `new_one_to_one_tool` | Có bob, annual reviews và promotions |

Đây là replay hàm fallback, không phải lượt gọi model/HTTP mới hoặc bằng chứng mọi
câu hỏi đều được xử lý đúng. Excerpt vẫn là văn bản nguồn, không tự trở thành một
câu trả lời ngữ nghĩa đạt. Xem [fallback_replay.json](fallback_replay.json).

## 4. Bộ lọc và kiểm tra đơn vị

- Chặn ngày hiệu lực tương lai trong Cypher chung cho nhánh entity và document,
  xét cả Document và Chunk. Ngày hiện tại được truyền rõ vào query.
- Version tương lai không làm mất version hiện hành hợp lệ.
- Bỏ fact `review_status=quarantined` khỏi candidate dù Document còn approved.
- Metadata mới bắt buộc effective_from là ngày ISO hợp lệ.
- Thêm phút/giây và kiểm tra đổi đơn vị đồng hồ chính xác. Nguồn 2 giờ không còn
  cho câu “2 phút” vượt gate; đổi đúng 2 giờ → 120 phút được chấp nhận.
- Không tự đổi working day/tháng/năm thành số giờ/ngày khi thiếu căn cứ chính sách.

Các kiểm tra số/đơn vị vẫn không phải bộ chứng minh toàn bộ claim/negation/điều kiện.
Không nâng kết quả gate thành semantic pass trong bộ chấm.

## Kiểm chứng và triển khai

Test mới bao gồm: không auto-pass fallback; coverage/pending; từ chối review cũ khi
raw đổi; không pass citation sai; legacy approved không làm triple thành nguồn tin;
fallback lấy được source 3/4; unit phút/giây; entity-path future leak; version hiện
hành đi cùng version tương lai; future chunk và quarantine.

Kết quả cuối xem [tests.log](tests.log), [verification.json](verification.json).
Test Neo4j chỉ dùng scope riêng `hr-test-dates-*`/`hr-test-*` rồi dọn. Không gọi
Gemini/Groq, không thay dữ liệu tiếng Anh hoặc metadata nguồn.

Để đưa thay đổi vào app đang chạy cần một lượt triển khai riêng. Việc áp dụng
các đề xuất graph cũng là thao tác riêng sau khi kiểm tra snapshot/generation;
bản local này không có lệnh tự apply hàng loạt.

Hướng dẫn: [semantic-review.md](../../../docs/semantic-review.md).
