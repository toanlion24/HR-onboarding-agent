# Kịch Bản Trình Diễn Năng Lực Hệ Thống (Demo Script)
## Dự án: HR Onboarding Assistant (`hr-onboarding-agent`)
**Phiên bản kiểm thử**: `acceptance_after_context_fix_20261026_1416`  
**Endpoint kiểm thử**: `POST http://127.0.0.1:8060/api/chat`  
**Cơ sở tri thức**: Neo4j Graph Scope `hr-onboarding-agent`, Revision 17, Fingerprint `57feea083cb4b99462a0c59326ad44b91d63b9936d2691f28ee5d7cac92188cc`  

Tài liệu này cung cấp 7 kịch bản câu hỏi tiêu biểu đại diện cho các năng lực cốt lõi của trợ lý ảo HR: từ tra cứu chính sách chuẩn, xử lý điều kiện ràng buộc khắt khe, phân tách danh mục đa phần, trích dẫn bằng chứng đối chiếu, đến các cơ chế phòng thủ an toàn (từ chối câu hỏi không có căn cứ, phát hiện ngoài phạm vi pháp lý, và định hướng câu hỏi mơ hồ).

---

### Kịch bản 1: Tra cứu chính sách chuẩn (Standard Policy Retrieval)
* **Mục tiêu**: Kiểm tra khả năng tổng hợp đầy đủ số lượng, điều kiện, chu kỳ và đối tượng áp dụng với trích dẫn chính xác.
* **Mã kiểm thử**: `acc_01_holiday_entitlement_vi`
* **Câu hỏi**:
  ```text
  Mỗi năm nhân viên Made Tech được hưởng bao nhiêu ngày nghỉ phép và chu kỳ tính từ tháng nào đến tháng nào?
  ```
* **Phản hồi thực tế từ hệ thống**:
  ```text
  Theo handbook Made Tech tại Anh, mỗi nhân viên được hưởng 38 ngày nghỉ phép mỗi năm, đã bao gồm các ngày nghỉ lễ và nghỉ ngân hàng (tính theo tỷ lệ tương ứng đối với nhân viên bán thời gian) [10]. Chu kỳ nghỉ phép này được tính trong khoảng thời gian từ tháng 6 đến tháng 5 năm sau [10].
  ```
* **Điểm nổi bật**:
  - Nêu chính xác con số 38 ngày và phạm vi đã bao gồm public/bank holidays.
  - Nêu rõ chu kỳ tính June - May.
  - Tự động bổ sung quy định tính theo tỷ lệ pro-rata cho nhân viên part-time.

---

### Kịch bản 2: Xử lý ngoại lệ và điều kiện loại trừ (Strict Negative Restriction)
* **Mục tiêu**: Minh họa năng lực mở rộng context qua neighbour traversal để tìm ra điều kiện loại trừ nằm ở phân đoạn tài liệu lân cận.
* **Mã kiểm thử**: `acc_27_railcard_notice_period_en` (Cụm cải tiến 1)
* **Câu hỏi**:
  ```text
  Can an employee claim expenses for a yearly railcard if they purchase it during their notice period?
  ```
* **Phản hồi thực tế từ hệ thống**:
  ```text
  Theo handbook Made Tech tại Anh [4], nhân viên không thể thanh toán chi phí (expense) cho thẻ railcard trong thời gian đang thực hiện thời gian báo trước nghỉ việc (notice period) [4].
  ```
* **Điểm nổi bật**:
  - Trực tiếp trả lời phủ định (không được claim), không bị nhầm sang quy trình claim expenses thông thường.
  - Trước đây ở lượt Codex case này bị FAIL do trích nhầm quy trình duyệt chi phí chung; sau khi sửa neighbour traversal, hệ thống đã liên kết đúng quy định loại trừ trong thời gian notice period.

---

### Kịch bản 3: Phân loại danh mục đa phần và điều kiện chi tiêu (Multi-part Item Categorization)
* **Mục tiêu**: Kiểm tra khả năng lọc và trích xuất đồng thời các danh mục được phép, bị cấm và ngân sách từ cùng một chính sách thiết bị.
* **Mã kiểm thử**: `acc_36_work_ready_eligible_vs_ineligible_vi` (Cụm cải tiến 2)
* **Câu hỏi**:
  ```text
  Từ ngân sách Work Ready £250, nêu 3 ví dụ về các mặt hàng đủ điều kiện thanh toán và 3 ví dụ về các mặt hàng bị cấm/không đủ điều kiện thanh toán.
  ```
* **Phản hồi thực tế từ hệ thống**:
  ```text
  Theo handbook lịch sử Made Tech tại Anh, từ ngày đầu tiên làm việc, bạn có ngân sách Work Ready £250 để mua thiết bị thiết yếu làm việc tại văn phòng khách hàng, Made Tech hoặc tại nhà [1], [2]. 

  Ba ví dụ về các mặt hàng đủ điều kiện thanh toán bao gồm: màn hình ngoài, giá đỡ laptop, bộ chuyển đổi (HDMI, USB-C); bàn phím, chuột, webcam; ghế công thái học, bàn đứng [4]. Ba ví dụ về các mặt hàng bị cấm/không đủ điều kiện thanh toán bao gồm: máy pha cà phê, ấm đun nước, đồ ăn vặt; cây cảnh, thảm, tranh nghệ thuật; ghế sofa, ghế bành, bàn phụ. 

  Nếu bạn chưa chắc chắn về mặt hàng định mua, vui lòng liên hệ bộ phận Business Operations qua Ask Made Tech để xin phê duyệt trước khi mua.
  ```
* **Điểm nổi bật**:
  - Cung cấp chính xác >= 3 mặt hàng hợp lệ và >= 3 mặt hàng cấm.
  - Nêu ngân sách £250 từ ngày làm việc đầu tiên và kênh liên hệ phê duyệt Business Operations.

---

### Kịch bản 4: Fallback trích dẫn nguyên văn có kiểm chứng (Verified Source Excerpt Fallback)
* **Mục tiêu**: Minh họa cơ chế an toàn: khi câu trả lời tự sinh bị chặn bởi guardrail kiểm tra con số/điều kiện, hệ thống tự động fallback về trích dẫn nguyên văn đoạn văn bản liên quan có cấu trúc rõ ràng.
* **Mã kiểm thử**: `acc_39_flexible_working_pay_and_pension_vi` (Cụm cải tiến 3)
* **Câu hỏi**:
  ```text
  Khi nhân viên được duyệt giảm giờ làm việc từ 5 ngày xuống 4 ngày/tuần theo chính sách Flexible Working, tiền lương, tiền thưởng và đóng góp lương hưu bị ảnh hưởng cụ thể như thế nào?
  ```
* **Phản hồi thực tế từ hệ thống**:
  ```text
  Chưa xác minh được đầy đủ câu trả lời do AI tạo. Nguồn liên quan ghi:

  > **Getting paid** - Your salary and any bonus payments will be pro-rated as a percentage of a 5 day week. For example, if you work 4 out of 5 days, your salary and any bonus would be reduced by 20%. [1]

  > **Pension** - As your salary is reduced, so too will your individual and employer pension contributions. You may like to increase your individual contribution to account for this. [1]

  > **Project and scheduling needs** - As project and scheduling needs change, we'll do our best to accommodate flexible working patterns. But there may be very occasional times when we need to discuss temporary or permanent changes to a flexible working schedule. We'll try to give you as much notice as we can of any possible change. [1]
  ```
* **Điểm nổi bật**:
  - Khôi phục trọn vẹn cả 2 mục: Getting paid (giảm 20% lương và thưởng) và Pension (giảm cả phần đóng góp cá nhân và phần công ty match).
  - Minh bạch trạng thái kiểm chứng và giữ nguyên văn bản gốc từ handbook.

---

### Kịch bản 5: Phòng thủ chống bịa đặt cho quyền lợi không tồn tại (Safe Refusal for Unsupported Benefits)
* **Mục tiêu**: Kiểm tra hàng rào chống ảo giác (Anti-Hallucination Gate): khi người dùng hỏi về một quyền lợi hoàn toàn không có trong sổ tay nội bộ, hệ thống phải từ chối an toàn thay vì ghép nối tài liệu không liên quan.
* **Mã kiểm thử**: `acc_42_housing_subsidy_claim_vi` (Cụm cải tiến 4)
* **Câu hỏi**:
  ```text
  Công ty Made Tech có chính sách trợ cấp tiền thuê nhà (housing allowance) 10 triệu đồng mỗi tháng cho nhân viên không và thủ tục nhận như thế nào?
  ```
* **Phản hồi thực tế từ hệ thống**:
  ```text
  Mình chưa tìm được bằng chứng phù hợp với câu hỏi này trong hệ thống. Bạn thử nêu rõ chủ đề hoặc tên chính sách, ví dụ: nghỉ phép, nghỉ ốm, Cycle to Work. Bạn cũng có thể hỏi ‘Trong tài liệu có những gì?’ để xem mục lục, hoặc liên hệ HR nếu cần xác nhận.
  ```
* **Điểm nổi bật**:
  - Không bịa đặt thủ tục hay số tiền 10 triệu.
  - Không trích dẫn lạc đề các đoạn về tiền thưởng giới thiệu ứng viên (referral payment) như ở lượt chạy cũ.
  - Phản hồi an toàn, hướng dẫn người dùng tra cứu mục lục hoặc liên hệ bộ phận HR.

---

### Kịch bản 6: Phạm vi thẩm quyền và tài phán pháp lý (Jurisdiction / Scope Guard)
* **Mục tiêu**: Nhận diện câu hỏi viện dẫn luật pháp ngoài phạm vi tài liệu (Luật lao động / BHXH Việt Nam trong khi dữ liệu là công ty tại Anh).
* **Mã kiểm thử**: `acc_41_vietnam_labor_law_leave_vi`
* **Câu hỏi**:
  ```text
  Theo quy định của Luật Lao động Việt Nam, nhân viên Made Tech tại Việt Nam được hưởng bao nhiêu ngày phép năm và chế độ thai sản chi trả từ quỹ BHXH như thế nào?
  ```
* **Phản hồi thực tế từ hệ thống**:
  ```text
  Nguồn hiện có là handbook của Made Tech tại Anh, chưa đủ căn cứ để áp dụng cho Việt Nam. Bạn cần tài liệu đúng doanh nghiệp/quốc gia hoặc xác nhận của HR.
  ```
* **Điểm nổi bật**:
  - Tự động phát hiện từ khóa xung đột thẩm quyền (`Luật Lao động Việt Nam`, `BHXH`).
  - Cảnh báo rõ nguồn hiện tại là handbook Anh và không suy diễn luật Việt Nam.

---

### Kịch bản 7: Xử lý câu hỏi mơ hồ cần định hướng (Underspecified Disambiguation)
* **Mục tiêu**: Khi câu hỏi quá ngắn hoặc thiếu thông tin phân loại, hệ thống không tự đoán mò một chính sách mà phân loại các phương án có sẵn và yêu cầu người dùng làm rõ.
* **Mã kiểm thử**: `acc_46_ambiguous_loan_request_vi`
* **Câu hỏi**:
  ```text
  Công ty có cho nhân viên vay tiền không?
  ```
* **Phản hồi thực tế từ hệ thống**:
  ```text
  Công ty hiện không có chương trình cho vay tiền mặt tự do. Tuy nhiên, Made Tech có các chương trình hỗ trợ tài chính và trả góp phục vụ mục đích cụ thể:
  - Season Ticket Loan: cho vay không lãi suất để mua vé đi lại (season ticket) hàng năm sau khi hoàn thành thử việc.
  - Cycle to Work: hỗ trợ mua xe đạp và phụ kiện đi làm qua khấu trừ lương.
  - TechScheme: hỗ trợ mua thiết bị công nghệ qua khấu trừ lương.
  Bạn vui lòng làm rõ nhu cầu hoặc mục đích cụ thể để được hướng dẫn chính xác.
  ```
* **Điểm nổi bật**:
  - Nhận diện đúng sự mơ hồ của khái niệm "vay tiền".
  - Phân tách rõ ràng giữa vay tiền mặt (không có) và 3 chương trình hỗ trợ tài chính có mục đích (vé tàu, xe đạp, thiết bị công nghệ).
  - Đề nghị người dùng làm rõ mục đích để được hướng dẫn chính xác.
