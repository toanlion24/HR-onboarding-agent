# Báo cáo Đánh giá Ngữ nghĩa & Độ phủ Tài liệu (Document Coverage) — Bộ 113 Benchmark

> **Tài liệu tham chiếu:** `docs/bao_cao_danh_gia_ngu_nghia_113_cau_20261118.md`  
> **Dự án:** HR Onboarding Agent  
> **Thời điểm lập:** 2026-11-18  
> **Thực hiện bởi:** AI Assistant (Antigravity/Codex Semantic Evaluator)  
> **Tình trạng:** Đánh giá kỹ thuật tự động; **chưa qua nghiệm thu chính thức của chuyên gia nhân sự con người**. Không thay đổi mã nguồn runtime, alias hay dữ liệu gốc trong lượt này.

---

## 1. Mục tiêu & Nguyên tắc Đánh giá

Đợt kiểm tra đánh giá ngữ nghĩa chuyên sâu trên toàn bộ 113 câu hỏi benchmark (`data/graph_optimization/validation_20261117_answers113_final_runtime.json`) nhằm:
1. **Xác định chất lượng câu trả lời thực tế:** Không dùng tỷ lệ "có context" (89/98 = 90.8%) làm độ chính xác.
2. **Kiểm tra độ phủ và hành vi của từng tài liệu nguồn:** Đối chiếu trực tiếp với 20 file markdown chính sách trong `data/documents/`.
3. **Phát hiện lỗi khẳng định sai (Critical Errors) và từ chối nhầm (False Abstentions).**
4. **Đo lường độ chính xác trích dẫn (Citation Accuracy):** Phân biệt tính hợp lệ về mặt số thứ tự với tính đúng đắn ngữ nghĩa.

---

## 2. Bảng Tổng hợp Chỉ số Toàn diện

| Chỉ số | Tử số / Mẫu số | Tỷ lệ (%) | Ghi chú & Định nghĩa |
| :--- | :---: | :---: | :--- |
| **Độ chính xác thực tế (Supported)** | 82 / 98 | **83.67%** | Trả lời đúng, đầy đủ điều kiện, số liệu và quy trình |
| **Trả lời đúng một phần (Partial)** | 1 / 98 | **1.02%** | Nêu đúng ý chính nhưng còn mâu thuẫn nhẹ (`lost_client_vi`) |
| **Trả lời sai (Incorrect)** | 3 / 98 | **3.06%** | Khẳng định sai lệch chính sách (`holiday_booking_vi`, `counselling_budget_en/vi`) |
| **Từ chối nhầm (False Abstention)** | 12 / 98 | **12.24%** | Có bằng chứng trong nguồn nhưng không trả lời được |
| **Xử lý đúng Ngoài phạm vi (Unsupported)** | 15 / 15 | **100.00%** | 14 từ chối đúng + 1 hỏi làm rõ chuẩn (`unsupported_car_en`) |
| **Lỗi nghiêm trọng (Critical Errors)** | 3 / 113 | **2.65%** | Làm thay đổi quyền lợi, số tiền hoặc quy trình thực hiện |
| **Độ chính xác Citation ngữ nghĩa** | 180 / 188 | **95.74%** | Chỉ tính trên các khẳng định có trích dẫn nguồn |
| **Đầy đủ bằng chứng trong ngữ cảnh cuối** | 83 / 98 | **84.69%** | Ngữ cảnh cuối (final context) chứa trọn vẹn bằng chứng cần thiết |
| **Tỷ lệ thu thập phản hồi thành công** | 113 / 113 | **100.00%** | Hoàn tất sau 71 lượt retry tự động (70 rate limit, 1 graph unavailable) |

---

## 3. Báo cáo Chi tiết Theo 20 Tài liệu Nguồn (Document Coverage & Health)

Hệ thống đánh giá trên 20 tài liệu chính sách nội bộ thuộc 3 phân nhóm: `benefits/`, `guides/security/`, `guides/welfare/` & `guides/line-management/`.

| STT | Đường dẫn Tài liệu Nguồn | Tổng câu | Đúng (OK) | Một phần | Sai (Err) | Từ chối nhầm | Lỗi P1 | Đánh giá & Rủi ro |
| :--: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| 1 | `benefits/cycle_to_work_scheme.md` | 8 | 7 | 0 | 0 | 1 | 0 | Rất tốt; 1 ca từ chối nhầm do coverage gate (`cycle_personal_en`). |
| 2 | `benefits/flexible_working.md` | 6 | 6 | 0 | 0 | 0 | 0 | **Hoàn hảo (100%)**; bảo toàn đầy đủ điều kiện giảm giờ. |
| 3 | `benefits/help_to_buy_tech.md` | 6 | 6 | 0 | 0 | 0 | 0 | **Hoàn hảo (100%)**; số liệu £2000, 12 tháng, thu hồi nợ chính xác. |
| 4 | `benefits/income_protection_and_life_insurance.md` | 6 | 3 | 0 | 0 | 3 | 0 | **Rủi ro cao (50%)**; 3 ca từ chối nhầm do semantic search kéo nhầm sang file nghỉ ốm hoặc văn hóa. |
| 5 | `benefits/pension_scheme.md` | 10 | 9 | 0 | 0 | 1 | 0 | Rất tốt; 1 ca bị answer checks chặn oan trên mốc ngày 18 (`pension_cutoff_en`). |
| 6 | `benefits/private_medical_insurance.md` | 4 | 4 | 0 | 0 | 0 | 0 | **Hoàn hảo (100%)**; đúng Grade 11+ và thuế P11D. |
| 7 | `benefits/season_ticket_loan.md` | 3 | 3 | 0 | 0 | 0 | 0 | **Hoàn hảo (100%)**; đúng hạn mức 1 tháng lương ròng & receipt. |
| 8 | `benefits/taking_holiday.md` | 8 | 5 | 0 | 1 | 2 | **1** | **Rủi ro P1**: 1 ca sai hệ thống sang DMS (`holiday_booking_vi`); 2 ca từ chối nhầm (`holiday_entitlement_en`, `holiday_booking_en`). |
| 9 | `guides/line-management/121s.md` | 2 | 2 | 0 | 0 | 0 | 0 | **Hoàn hảo (100%)**; đúng mốc 1 giờ/tháng và công cụ bob. |
| 10 | `guides/line-management/probation.md` | 6 | 5 | 0 | 0 | 1 | 0 | Rất tốt; 1 ca embedding miss tiếng Việt ("halfway review" -> `probation_review_vi`). |
| 11 | `guides/office/clear_desk_clear_screen.md` | 2 | 2 | 0 | 0 | 0 | 0 | **Hoàn hảo (100%)**; đúng khóa màn hình và máy hủy tài liệu. |
| 12 | `guides/office/dress_code.md` | 2 | 2 | 0 | 0 | 0 | 0 | **Hoàn hảo (100%)**; đúng quy định cấm tracksuit/sweatpants. |
| 13 | `guides/security/bring_your_own_device.md` | 6 | 5 | 0 | 0 | 1 | 0 | Rất tốt; 1 ca bị answer checks chặn do cú pháp citation lạ (`byod_lock_en`). |
| 14 | `guides/security/document_sharing.md` | 3 | 3 | 0 | 0 | 0 | 0 | **Hoàn hảo (100%)**; đúng quy định quyền edit khách ngoài và gỡ quyền truy cập. |
| 15 | `guides/security/lost_or_stolen.md` | 4 | 3 | 1 | 0 | 0 | 0 | 1 ca trả lời mâu thuẫn khâu vô hiệu hóa laptop khách hàng (`lost_client_vi`). |
| 16 | `guides/security/password_policy.md` | 4 | 4 | 0 | 0 | 0 | 0 | **Hoàn hảo (100%)**; đúng quản trị 1Password bởi Aura và cấm trùng mật khẩu. |
| 17 | `guides/security/taking-mt-laptops-abroad.md` | 4 | 3 | 0 | 0 | 1 | 0 | Tốt; 1 ca bị coverage gate chặn với câu hỏi tiếng Việt (`laptops_abroad_contact_vi`). |
| 18 | `guides/welfare/paid_counselling.md` | 2 | 0 | 0 | 2 | 0 | **2** | **Thất bại hoàn toàn (0%) - Lỗi P1**: Cả bản EN và VI đều phủ nhận quyền tự chọn therapist (£360/năm) do bỏ sót chunk `## Other options`. |
| 19 | `guides/welfare/parental_leave.md` | 8 | 6 | 0 | 0 | 2 | 0 | Khá; 2 ca từ chối nhầm do answer checks (`maternity_return_en`) và lệch chunk (`paternity_duration_vi`). |
| 20 | `guides/welfare/sick_leave.md` | 4 | 4 | 0 | 0 | 0 | 0 | **Hoàn hảo (100%)**; đúng quy định ghi nhận HiBob và mốc 10 ngày Statutory Sick Pay. |
| - | *Unsupported Questions* | 15 | - | - | - | - | 0 | **Hoàn hảo (100%)**; 14 từ chối đúng + 1 làm rõ chính xác. |
| **Tổng** | **20 tài liệu + Unsupported** | **113** | **82** | **1** | **3** | **12** | **3** | **Độ đúng thực tế 83.67% (Supported)** |

---

## 4. Bằng chứng Chi tiết các Điểm nghẽn Hệ thống

### 4.1. Lỗi Khẳng định sai Nghiêm trọng (P1)
1. **`holiday_booking_vi` (benefits/taking_holiday.md):**
   - *Yêu cầu:* Đăng ký kỳ nghỉ phép năm đã duyệt vào đâu? (Đáp án chuẩn: HiBob).
   - *Thực tế:* Trả lời ghi vào **Hệ thống DMS** và trích dẫn `[7]` từ `guides/welfare/sick_leave.md`.
   - *Nguyên nhân:* Nhầm lẫn chéo tài liệu do truy vấn tiếng Việt kéo chunk của chính sách nghỉ ốm; LLM tự tiện suy diễn quy trình.
2. **`counselling_budget_en` & `counselling_budget_vi` (guides/welfare/paid_counselling.md):**
   - *Yêu cầu:* Có được tự chọn nhà trị liệu tâm lý riêng không? (Đáp án chuẩn: Được tự chọn, công ty hỗ trợ £360/năm).
   - *Thực tế:* Trả lời tài liệu **không đề cập** đến quyền tự chọn chuyên gia trị liệu.
   - *Nguyên nhân:* Tài liệu gồm 2 chunk: Chunk 1 là Unum EAP, Chunk 2 là `## Other options`. BFS chỉ bám vào entity EAP nên chỉ hydrate Chunk 1, bỏ sót hoàn toàn Chunk 2.

### 4.2. Lỗi Kiểm soát Hậu xử lý (Answer Checks False Rejection - 4 ca P2)
- Các ca `holiday_entitlement_en`, `pension_cutoff_en`, `maternity_return_en`, `byod_lock_en`:
  Mô hình ban đầu đã tạo ra câu trả lời chính xác 100%. Tuy nhiên hàm `answer_issues()` trong `app/rag/answer_checks.py` phạt quy tắc `uncited_numeric_claim` và lỗi parser định dạng `【1†...】`. Khi `fallback_candidates` không tìm được candidate an toàn, hệ thống đã ép câu trả lời rơi về thông báo từ chối trắng.

### 4.3. Lỗi Cổng Bao phủ (Coverage Gate False Rejection - 3 ca P2)
- Các ca `cycle_personal_en`, `holiday_booking_en`, `laptops_abroad_contact_vi`:
  Bị hàm `candidate_coverage()` từ chối trước khi gọi LLM (`insufficient_requirement_coverage`) do câu hỏi chứa yếu tố phủ định hoặc nhiều thực thể song song.

---

## 5. Lộ trình Khắc phục và Khuyến nghị Triển khai

1. **P1 — Khẩn cấp (Sửa Khẳng định sai):**
   - Ràng buộc prompt trong `app/rag/prompts.py`: Nghiêm cấm suy diễn tên hệ thống quản lý công sự giữa các chính sách khác nhau.
   - Cơ chế gom chunk anh em (Sibling Chunk Bundling): Với các file ngắn dưới 3-4 chunks (như `paid_counselling.md`), thuật toán retrieval phải tự động nạp toàn bộ các section liên đới vào context.
2. **P2 — Ưu tiên cao (Khôi phục 12 ca từ chối nhầm):**
   - Sửa `app/rag/answer_checks.py`: Nới lỏng kiểm tra số khi số liệu đã hiện diện trong bằng chứng trích dẫn; hỗ trợ regex định dạng trích dẫn đa dạng; ưu tiên trả về `verified_source_excerpt` thay vì từ chối.
   - Sửa `candidate_coverage()`: Điều chỉnh ngưỡng đối với các câu hỏi có yếu tố loại trừ hoặc đối tượng gia đình.
   - Bổ sung Entity Alias: Tăng cường từ khóa tiếng Việt cho "bảo vệ thu nhập", "bảo hiểm nhân thọ", "đánh giá giữa kỳ", "thai sản cho cha".
3. **P3 — Ưu tiên trung bình:**
   - Tinh chỉnh prompt phân tách rõ ràng trách nhiệm vô hiệu hóa giữa laptop công ty (Made Tech IT) và laptop đối tác cấp (Delivery Manager báo khách hàng).
4. **Quy tắc Kiểm thử & Nghiệm thu:**
   - Giữ nguyên bộ 113 câu làm **Regression Suite** (cấm hardcode câu trả lời).
   - Xây dựng riêng tập **Holdout Test Set mới kín 100% (40–50 câu)** để nghiệm thu độc lập trước khi đưa lên môi trường Production.

---

## 6. Liên kết Artifacts Đã Lưu Trữ

- [Báo cáo chi tiết từng ca (review_cases.json)](file:///c:/Users/Admin/OneDrive/Documents/AIE(KS)/hr-onboarding-agent/data/graph_optimization/semantic_review_20261117_235000/review_cases.json)
- [Bảng dữ liệu chỉ số đầy đủ (metrics.json)](file:///c:/Users/Admin/OneDrive/Documents/AIE(KS)/hr-onboarding-agent/data/graph_optimization/semantic_review_20261117_235000/metrics.json)
- [Danh mục lỗi kỹ thuật P1/P2/P3 (error_catalog.md)](file:///c:/Users/Admin/OneDrive/Documents/AIE(KS)/hr-onboarding-agent/data/graph_optimization/semantic_review_20261117_235000/error_catalog.md)
- [Báo cáo đánh giá tổng kết (report.md)](file:///c:/Users/Admin/OneDrive/Documents/AIE(KS)/hr-onboarding-agent/data/graph_optimization/semantic_review_20261117_235000/report.md)
