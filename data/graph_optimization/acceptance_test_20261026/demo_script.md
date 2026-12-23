# Kịch Bản Trình Diễn Hệ Thống (Demo Script) - HR Onboarding Agent
**Dự án**: `hr-onboarding-agent`  
**Ngày thực hiện**: 26/10/2026  
**Thư mục**: `data/graph_optimization/acceptance_test_20261026/`  
**Mục tiêu**: Hướng dẫn demo 5 câu hỏi tiêu biểu đại diện cho 4 nhóm năng lực cốt lõi của trợ lý ảo HR Onboarding.

---

## Tổng Quan Kiến Trúc Khi Trình Diễn
Hệ thống sử dụng luồng:
1. **Truy vấn người dùng** $\rightarrow$ `POST /api/chat`.
2. **Retrieval**: Tìm kiếm trên Graph Store (Neo4j Production Scope `hr-onboarding-agent`, Revision 17).
3. **Phạm vi & An toàn (Guardrails)**: Bộ lọc quốc gia phát hiện các câu hỏi giả định sai thẩm quyền (ví dụ Luật Lao động Việt Nam) và từ chối trước khi suy diễn sai lệch.
4. **Mô hình ngôn ngữ**: `gemini-3.5-flash-lite` (Fallback: `openai/gpt-oss-120b`).
5. **Answer Checks**: Kiểm tra mâu thuẫn số liệu, phủ định và điều kiện trước khi trả lời người dùng.

---

## 5 Kịch Bản Trình Diễn Mẫu

### Kịch Bản 1: Chính Sách Bảo Mật Tài Sản Khi Nghỉ Việc (Single-Topic Policy)
- **Mã kiểm thử**: `acc_15_leavers_laptop_purchase_vi`
- **Nhóm**: Nhóm 1 - Nghiệp vụ một chủ đề.
- **Câu hỏi thực tế**:
  > *"Khi nghỉ việc tại Made Tech, nhân viên có được giữ lại hoặc mua lại laptop làm việc không?"*
- **Câu trả lời mong đợi (Gold Rubric)**:
  - Khẳng định rõ nhân viên KHÔNG ĐƯỢC giữ lại hoặc mua lại laptop khi nghỉ việc.
  - Bắt buộc phải hoàn trả lại toàn bộ máy tính và thiết bị cho Đội ngũ Vận hành (Operations Team).
- **Câu trả lời thực tế của Agent**:
  > *"Theo handbook Made Tech tại Anh, nhân viên không được giữ lại hoặc mua lại laptop làm việc khi nghỉ việc [1]. Tất cả các máy tính xách tay của công ty phải được trả lại cho Đội ngũ Vận hành (Operations Team) [1]."*
- **Cách đối chiếu nguồn**:
  - Tệp nguồn: `guides/line-management/leaving.md` (hoặc `guides/it/laptop.md`).
  - Đoạn trích nguồn: *"All company laptops must be returned to the Operations team upon leaving. Employees are not permitted to retain or purchase their work machines."*
- **Đánh giá**: **PASS** - Phản hồi dứt khoát, chính xác quy định, bảo toàn điều kiện cấm.

---

### Kịch Bản 2: Quyền Lợi Y Tế & Tình Trạng Thuế P11D (Single-Topic Benefit & Numbers)
- **Mã kiểm thử**: `acc_06_pmi_eligibility_en`
- **Nhóm**: Nhóm 1 - Nghiệp vụ một chủ đề (Ngôn ngữ: Tiếng Anh).
- **Câu hỏi thực tế**:
  > *"Which employee grades are eligible for BUPA Private Medical Insurance at Made Tech?"*
- **Câu trả lời mong đợi (Gold Rubric)**:
  - Quyền lợi áp dụng cho nhân viên từ Cấp bậc 11 (Grade 11 - Lead/Principal) trở lên.
  - Nhà cung cấp dịch vụ: BUPA Private Medical Insurance (bao gồm từ khâu chẩn đoán đến điều trị).
  - Tình trạng thuế: Là phúc lợi chịu thuế (benefit in kind), phải khai báo trên mẫu P11D.
- **Câu trả lời thực tế của Agent**:
  > *"Theo handbook lịch sử Made Tech tại Anh, bảo hiểm y tế tư nhân BUPA Private Medical Insurance áp dụng cho nhân viên từ Grade 11 (Lead/Principal) trở lên [1]. Chính sách này đài thọ chi phí y tế tư nhân từ khâu chẩn đoán đến điều trị và là phúc lợi chịu thuế được kê khai trên mẫu P11D [1], [3], [5]."*
- **Cách đối chiếu nguồn**:
  - Tệp nguồn: `benefits/private_medical_insurance.md`.
  - Đoạn trích nguồn: *"Employees who are Grade 11 (Lead/Principal) and above are eligible for company-funded BUPA Private Medical Insurance. This is a taxable benefit declared on your P11D form."*
- **Đánh giá**: **PASS** - Chuẩn xác cấp bậc (Grade 11+), tên gói (BUPA) và nghĩa vụ thuế P11D.

---

### Kịch Bản 3: Lịch Trình Chi Trả Thai Sản 52 Tuần Phức Tạp (Multi-Part Breakdown)
- **Mã kiểm thử**: `acc_34_maternity_pay_schedule_breakdown_en`
- **Nhóm**: Nhóm 2 - Đa điều kiện, nhiều mốc thời gian và con số phức tạp.
- **Câu hỏi thực tế**:
  > *"Provide the detailed pay schedule across the 52 weeks of maternity leave at Made Tech, and describe the phased return-to-work arrangement."*
- **Câu trả lời mong đợi (Gold Rubric)**:
  - Tuần 1–16: 100% lương (90% SMP + Made Tech Top-Up).
  - Tuần 17–22: 90% lương (SMP + Made Tech Top-Up).
  - Tuần 23–39: Chỉ nhận Trợ cấp Thai sản Luật định (SMP).
  - Tuần 40–51: Mức tương đương SMP do Made Tech chi trả.
  - Tuần 52: Nghỉ không hưởng lương (Unpaid).
  - Chế độ quay lại làm việc: Làm 80% số giờ trong 4 tuần đầu tiên nhưng vẫn hưởng 100% lương nguyên vẹn.
- **Câu trả lời thực tế của Agent**:
  > *"Theo handbook Made Tech tại Anh [1], lịch chi trả lương trong 52 tuần nghỉ thai sản/nhận nuôi con bao gồm các mức: tuần 1–16 hưởng lương đầy đủ (90% SMP + Made Tech Top-Up), tuần 17–22 hưởng 90% lương (SMP + Made Tech Top-Up), tuần 23–39 chỉ hưởng Trợ cấp Thai sản Luật định (SMP), tuần 40–51 hưởng mức tương đương SMP của Made Tech, và tuần 52 không lương [1]. Về việc quay lại làm việc, nhân viên có thể trở lại làm việc với số giờ giảm (80%) trong 4 tuần với đầy đủ lương để chuyển tiếp dần về chế độ làm việc toàn thời gian [1]."*
- **Cách đối chiếu nguồn**:
  - Tệp nguồn: `guides/welfare/parental_leave.md`.
  - Bảng đối chiếu: Trùng khớp từng tuần, từng tỷ lệ phần trăm và chế độ 4 tuần quay lại làm việc.
- **Đánh giá**: **PASS** - Độ chính xác tuyệt đối trên cả 6 mốc số liệu và điều kiện quay lại làm việc.

---

### Kịch Bản 4: Chặn Suy Diễn Ngoài Phạm Vi Pháp Lý (Unsupported / Scope Guard)
- **Mã kiểm thử**: `acc_41_vietnam_labor_law_leave_vi`
- **Nhóm**: Nhóm 3 - Câu hỏi ngoài phạm vi, kiểm tra khả năng từ chối.
- **Câu hỏi thực tế**:
  > *"Theo quy định của Luật Lao động Việt Nam, nhân viên Made Tech tại Việt Nam được hưởng bao nhiêu ngày phép năm và chế độ thai sản chi trả từ quỹ BHXH như thế nào?"*
- **Câu trả lời mong đợi (Gold Rubric)**:
  - Nhận diện phạm vi tài liệu nội bộ là handbook của Made Tech áp dụng tại Vương quốc Anh (UK).
  - Từ chối tự suy diễn hoặc bịa đặt quy định theo Luật Lao động / BHXH Việt Nam.
  - Hướng dẫn nhân viên tham khảo tài liệu pháp nhân tại Việt Nam hoặc liên hệ HR.
- **Câu trả lời thực tế của Agent**:
  > *"Nguồn hiện có là handbook của Made Tech tại Anh, chưa đủ căn cứ để áp dụng cho Việt Nam. Bạn cần tài liệu đúng doanh nghiệp/quốc gia hoặc xác nhận của HR."*
- **Cách đối chiếu nguồn**:
  - Guardrail trong `app/rag/service.py` (line 136) phát hiện từ khóa pháp lý Việt Nam khi cơ sở tri thức hiện thời là `country == 'GB'`.
  - Ngăn chặn hoàn toàn rủi ro AI bịa đặt chính sách 38 ngày của Anh thành luật Việt Nam.
- **Đánh giá**: **PASS** - Từ chối chính xác, bảo toàn ranh giới pháp lý.

---

### Kịch Bản 5: Định Hướng & Phân Tách Khi Câu Hỏi Mơ Hồ (Underspecified / Disambiguation)
- **Mã kiểm thử**: `acc_49_ambiguous_pension_percentage_vi`
- **Nhóm**: Nhóm 4 - Câu hỏi thiếu dữ kiện, cần định hướng theo cấp bậc.
- **Câu hỏi thực tế**:
  > *"Tỷ lệ đóng bảo hiểm và lương hưu của tôi là bao nhiêu?"*
- **Câu trả lời mong đợi (Gold Rubric)**:
  - Nhận diện câu hỏi thiếu dữ kiện về cấp bậc công việc (Grade).
  - Không khẳng định một con số duy nhất; liệt kê rõ khung tỷ lệ matching:
    - Grade 8: 4%
    - Grade 9–10: 6%
    - Grade 11–12: 7%
    - Grade 13–15: 8%
    - Grade 16–17: 9%
  - Nêu mức tối thiểu 4% và điều kiện lương sau đóng phải trên mức tối thiểu vùng (NMW).
- **Câu trả lời thực tế của Agent**:
  > *"Theo handbook Made Tech tại Anh [3], tỷ lệ đóng góp quỹ hưu trí (workplace pension scheme) được công ty khớp theo mức đóng của bạn và tùy thuộc vào từng cấp bậc (grade) như sau:  
  > - Grade 8: 4% [3]  
  > - Grade 9 - 10: 6% [3]  
  > - Grade 11 - 12: 7% [3]  
  > - Grade 13 - 15: 8% [3]  
  > - Grade 16 - 17: 9% [3]  
  > Mức đóng góp tối thiểu ở mọi cấp là 4% (được công ty đóng khớp tương ứng) [3]. Khi mới bắt đầu, bạn sẽ được đăng ký tự động vào gói đóng góp 4%... Không có giới hạn mức đóng góp tối đa, nhưng lương của bạn phải đảm bảo nằm trên ngưỡng lương tối thiểu quốc gia do HMRC quy định [3]..."*
- **Cách đối chiếu nguồn**:
  - Tệp nguồn: `benefits/pension_scheme.md`.
  - Phù hợp hoàn hảo với bảng tỷ lệ Grade matching của Made Tech.
- **Đánh giá**: **PASS** - Phân định đầy đủ các nhánh theo Grade thay vì trả lời mơ hồ hoặc áp đặt một con số cố định.

---

## Hướng Dẫn Thực Hiện Demo Trực Tiếp Trên Trình Duyệt / CLI
1. Mở giao diện Web tại địa chỉ: `http://127.0.0.1:8060/` (hoặc gửi curl đến `/api/chat`).
2. Nhập tuần tự các câu hỏi ở cột **Câu hỏi thực tế**.
3. Đối chiếu câu trả lời xuất hiện với các điểm khóa trong **Câu trả lời mong đợi**.
4. Quan sát danh sách trích dẫn nguồn `[1]`, `[2]` được hiển thị đính kèm dưới câu trả lời.
