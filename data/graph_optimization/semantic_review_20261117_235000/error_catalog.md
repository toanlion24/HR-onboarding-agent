# Danh mục lỗi và Phân tích nguyên nhân (Error Catalog)

> **Bộ dữ liệu đánh giá:** 113 câu hỏi benchmark (`validation_20261117_answers113_final_runtime.json`)  
> **Thời điểm đánh giá:** 2026-11-17 16:51:51 UTC  
> **Công cụ đánh giá:** AI Assistant Semantic Evaluator (Codex Review Protocol)  
> **Tình trạng:** Bản đánh giá kỹ thuật độc lập; chưa qua kiểm duyệt của chuyên gia HR con người.

---

## 1. Tổng quan phân loại mức độ nghiêm trọng

| Mức độ | Định nghĩa | Số lượng | Danh sách Case ID |
| :--- | :--- | :---: | :--- |
| **P1 - Critical** | Khẳng định sai nghiêm trọng làm thay đổi quyền lợi, quy trình, hệ thống đăng ký hoặc mất quyền lợi của nhân viên. | **3** | `holiday_booking_vi`, `counselling_budget_en`, `counselling_budget_vi` |
| **P2 - High** | Từ chối nhầm câu hỏi có trong tài liệu (false abstention) do cơ chế answer checks, coverage gate hoặc tìm kiếm ngữ cảnh. | **12** | `holiday_entitlement_en`, `pension_cutoff_en`, `cycle_personal_en`, `holiday_booking_en`, `life_amount_en`, `maternity_return_en`, `probation_review_vi`, `byod_lock_en`, `laptops_abroad_contact_vi`, `income_percentage_vi`, `life_amount_vi`, `paternity_duration_vi` |
| **P3 - Medium** | Trả lời một phần có chứa thông tin mâu thuẫn nhẹ hoặc lỗi trích dẫn không ảnh hưởng cốt lõi quyền lợi. | **1** | `lost_client_vi` |

---

## 2. Chi tiết lỗi Mức độ P1 (Critical Errors)

### [P1.1] `holiday_booking_vi` — Hướng dẫn sai hệ thống ghi nhận kỳ nghỉ phép
- **Câu hỏi:** "Sau khi kỳ nghỉ được đồng ý, tôi cần đặt nó ở đâu?"
- **Đầu ra thực tế của bot:**
  > "Theo tài liệu nội bộ, khi nghỉ phép đã được đồng ý, bạn cần ghi nhận vào **Hệ thống DMS** (Document Management System) như được nêu trong chính sách vắng mặt [7]..."
- **Nguồn đúng:** `benefits/taking_holiday.md`
- **Nội dung chuẩn trong nguồn:**
  > *"Once your holiday has been agreed with your team and Delivery Manager, you must book it on HiBob."*
- **Nguyên nhân chính:** `generation_unsupported_claim`
- **Nguyên nhân phụ:** `ranking_or_context_selection`, `citation_mismatch`
- **Bằng chứng kỹ thuật:** Retrieval hydrate các đoạn từ `guides/welfare/sick_leave.md` (chứa cụm từ *"Absence Policy (available on our DMS)"*) và `README.md` thay vì `taking_holiday.md`. LLM đã tự suy diễn rằng kỳ nghỉ thông thường cũng nộp trên DMS và gắn citation `[7]` vào tài liệu nghỉ ốm.
- **Tác động:** Nhân viên làm theo sẽ nộp đơn vào sai hệ thống, vi phạm quy trình vận hành và không được ghi nhận nghỉ phép trên HiBob.
- **Hướng khắc phục:**
  1. Thêm quy tắc ràng buộc chặt chẽ trong prompt: Không suy diễn hệ thống quản lý nhân sự giữa các chính sách khác nhau (nghỉ ốm vs nghỉ phép năm).
  2. Bổ sung entity linking cho từ khóa tiếng Việt "đặt kỳ nghỉ / book holiday" trỏ trực tiếp tới entity `HiBob` và file `taking_holiday.md`.
  3. Cải tiến `answer_checks` để bắt các câu trả lời gán hệ thống (DMS/HiBob) mà không có trích dẫn từ chính sách tương ứng.

---

### [P1.2] `counselling_budget_en` — Phủ nhận quyền tự chọn chuyên gia tâm lý và hỗ trợ £360
- **Câu hỏi:** "Can I choose my own therapist or counsellor under Paid Counselling?"
- **Đầu ra thực tế của bot:**
  > "Theo tài liệu “Paid Counselling” của Made Tech (Anh) chỉ nêu rằng chương trình hỗ trợ nhân viên bao gồm counselling và “Unlimited Mental Health consultations and support” [8][1]. Tài liệu không đề cập tới việc nhân viên có thể tự chọn nhà trị liệu hoặc counsellor riêng... Vì vậy, mình chưa thấy thông tin về quyền tự chọn nhà trị liệu trong chính sách hiện có."
- **Nguồn đúng:** `guides/welfare/paid_counselling.md` (mục `## Other options`)
- **Nội dung chuẩn trong nguồn:**
  > *"You are also welcome to pick your own therapist/counsellor. We will contribute £360 per year towards these sessions."*
- **Nguyên nhân chính:** `ranking_or_context_selection`
- **Nguyên nhân phụ:** `bfs_expansion_miss`, `generation_unsupported_claim`
- **Bằng chứng kỹ thuật:** Toàn bộ 10 facts được hydrate đều lấy từ chunk đầu tiên `8d0ceea0...` (Unum Employee Assistance) mà bỏ sót hoàn toàn chunk thứ hai chứa mục `## Other options`. LLM thấy ngữ cảnh không có nên khẳng định phủ định sai rằng tài liệu không cho phép tự chọn.
- **Tác động:** Tước đoạt quyền lợi được công ty tài trợ £360/năm cho dịch vụ trị liệu tâm lý tự chọn của nhân viên.
- **Hướng khắc phục:**
  1. Với các tài liệu ngắn có cấu trúc mục kế tiếp (`## Other options`), thuật toán context selection cần gom toàn bộ các section anh em (sibling chunks) trong cùng một tài liệu vào context.
  2. Khắc phục BFS expansion để duyệt qua các quan hệ ngữ nghĩa `OFFERS` / `SUBSIDIZES` liên kết với `counselling`.

---

### [P1.3] `counselling_budget_vi` — Phủ nhận quyền tự chọn chuyên gia tâm lý (bản Tiếng Việt)
- **Câu hỏi:** "Tôi có được tự chọn chuyên gia tâm lý/trị liệu riêng trong chính sách tư vấn trả phí không?"
- **Đầu ra thực tế của bot:**
  > "Theo chính sách “Employee Assistance Programme” của Made Tech (được ghi trong handbook tại Anh) chỉ nêu rằng chương trình cung cấp “Unlimited Mental Health consultations and support”... nhưng tài liệu không đề cập đến việc nhân viên có thể tự chọn chuyên gia tâm lý/trị liệu riêng..."
- **Nguồn đúng:** `guides/welfare/paid_counselling.md`
- **Nguyên nhân & Hướng sửa:** Đồng nhất với [P1.2].

---

## 3. Chi tiết lỗi Mức độ P2 (False Abstentions - 12 ca)

### Nhóm P2.A: Do bộ kiểm tra hậu xử lý quá chặt (`answer_check_false_rejection`) - 4 ca
1. **`holiday_entitlement_en`**
   - *Thực tế:* Model đã trả lời chính xác: *"38 ngày nghỉ... gồm cả ngày lễ... bán thời gian tính theo tỷ lệ"*.
   - *Lý do bị chặn:* `answer_checks` báo `uncited_numeric_claim` do số `38` không có dấu citation nằm sát cạnh. Fallback không tìm được candidate an toàn nên rơi về từ chối.
   - *Hướng sửa:* Cho phép số xuất hiện trong câu trả lời nếu số đó có mặt trong verbatim evidence của các chunk được trích dẫn; fallback về `verified_source_excerpt` thay vì từ chối trắng.
2. **`pension_cutoff_en`**
   - *Thực tế:* Model trả lời đúng mốc ngày 18 hàng tháng (trước ngày 18 xử lý cùng tháng, sau ngày 18 chuyển tháng sau).
   - *Lý do bị chặn:* `uncited_numeric_claim` trên mốc ngày 18.
   - *Hướng sửa:* Nới lỏng kiểm tra số đối với các ngày trong tháng đã xuất hiện trong context.
3. **`maternity_return_en`**
   - *Thực tế:* Model trả lời đúng lịch trình trở lại làm việc 80% (30 giờ) trong 4 tuần hưởng nguyên lương.
   - *Lý do bị chặn:* `uncited_numeric_claim` và `unsupported_number` trên tỷ lệ 80% và thời gian 4 tuần.
   - *Hướng sửa:* Nhận diện tỷ lệ phần trăm và tuần lễ tương thích với facts của `parental_leave.md`.
4. **`byod_lock_en`**
   - *Thực tế:* Model trả lời đúng 2 phút khóa màn hình.
   - *Lý do bị chặn:* Model dùng ký hiệu citation lạ `【1†L1-L3】` làm parser citation bị trượt, dẫn đến `missing_citation` và `uncited_numeric_claim`.
   - *Hướng sửa:* Chuẩn hóa parser citation để nhận diện các biến thể định dạng `【N†...】` trước khi chạy `answer_checks`.

### Nhóm P2.B: Do Cổng bao phủ trước câu trả lời (`coverage_gate_false_rejection`) - 3 ca
1. **`cycle_personal_en`** (Can I use Cycle to Work to buy a bike for my partner?)
   - *Lý do bị chặn:* `fallback_reason: insufficient_requirement_coverage`. Câu hỏi có thực thể phủ định "partner" khiến coverage gate đánh giá thiếu facet coverage dù đã hydrate đúng chunk `cycle_to_work_scheme.md`.
   - *Hướng sửa:* Không chặn coverage gate khi chunk đã có điều kiện loại trừ ("must be for yourself").
2. **`holiday_booking_en`** (Which system must I put approved holiday into?)
   - *Lý do bị chặn:* `insufficient_requirement_coverage` dù chunk `taking_holiday.md` đã có mặt.
   - *Hướng sửa:* Điều chỉnh ngưỡng facet matching cho câu hỏi hỏi về hệ thống/công cụ.
3. **`laptops_abroad_contact_vi`** (Trước khi mang laptop ra nước ngoài... trao đổi với ai?)
   - *Lý do bị chặn:* `insufficient_requirement_coverage` với câu hỏi tiếng Việt có nhiều chủ thể (DM, People Team).
   - *Hướng sửa:* Cho phép gọi model khi ít nhất một chủ thể chính đạt độ tin cậy cao.

### Nhóm P2.C: Do Lỗi tìm kiếm, phân phối và chọn lọc ngữ cảnh (`ranking_or_context_selection`, `embedding_miss`) - 5 ca
1. **`income_percentage_vi`**
   - *Thực tế:* Bot trả lời văn bản không có thông tin về Income Protection.
   - *Nguyên nhân:* Nhầm sang `sick_leave.md` do từ "ốm đau nặng". Cần alias "bảo vệ thu nhập" -> `benefits/income_protection_and_life_insurance.md`.
2. **`life_amount_vi`**
   - *Thực tế:* Bot trả lời không có thông tin mức chi trả bảo hiểm nhân thọ.
   - *Nguyên nhân:* Vector search tiếng Việt kéo nhầm `company/about.md`. Cần tăng trọng số cho entity "bảo hiểm nhân thọ" -> `benefits/income_protection_and_life_insurance.md`.
3. **`life_amount_en`**
   - *Thực tế:* Bị từ chối do ngữ cảnh chỉ chứa phần Income Protection mà thiếu phần Life Insurance (4x annual salary).
   - *Nguyên nhân:* Chunking chia tách hai phần trong cùng một file nhưng BFS không liên kết được cả hai.
4. **`paternity_duration_vi`**
   - *Thực tế:* Bot trả lời tài liệu không nêu số tuần trả nguyên lương cho paternity leave.
   - *Nguyên nhân:* Retrieval lấy chunk Maternity/Adoption leave thay vì chunk Paternity leave trong `parental_leave.md`.
5. **`probation_review_vi`**
   - *Thực tế:* Bot từ chối với best_score = 0.0.
   - *Nguyên nhân:* Embedding miss hoàn toàn cho câu hỏi "Đánh giá giữa kỳ (halfway review)". Cần cải thiện chỉ mục ngữ nghĩa đa ngữ cho cụm "halfway review / đánh giá giữa kỳ".

---

## 4. Chi tiết lỗi Mức độ P3 (Partial / Minor Issues - 1 ca)

### [P3.1] `lost_client_vi` — Mâu thuẫn nhẹ về đơn vị vô hiệu hóa laptop khách hàng
- **Câu hỏi:** "Mất máy tính khách hàng cấp thì báo ai để vô hiệu hóa thiết bị?"
- **Đầu ra thực tế của bot:**
  > Đoạn 1 nêu: Thông báo cho Business Operations Team để họ vô hiệu hoá thiết bị...  
  > Đoạn 2 nêu: Nếu là laptop khách hàng cấp, trước tiên liên hệ Delivery Manager để phối hợp khách hàng vô hiệu hoá...  
  > Đoạn kết nêu: Việc vô hiệu hoá thiết bị cụ thể được thực hiện qua Business Operations Team.
- **Nguồn đúng:** `guides/security/lost_or_stolen.md`
- **Nội dung chuẩn trong nguồn:**
  > *"Tell your Delivery Manager as soon as possible so they can coordinate with the client to have the device disabled and prevent access"*
- **Nguyên nhân:** Mô hình gộp hai quy trình khác nhau (laptop Made Tech do Operations tắt, laptop khách hàng do Delivery Manager báo khách hàng tắt) vào một câu trả lời gây mâu thuẫn.
- **Hướng sửa:** Bổ sung chỉ dẫn trong prompt yêu cầu phân tách rạch ròi quy trình theo từng loại thiết bị, không trộn lẫn trách nhiệm.
