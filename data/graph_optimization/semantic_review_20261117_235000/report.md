# Báo cáo Đánh giá Ngữ nghĩa Bộ 113 Câu hỏi Benchmark
**Dự án:** HR Onboarding Agent  
**Thời điểm thực hiện:** 2026-11-17 16:51:51 UTC  
**Người thực hiện:** AI Assistant (Antigravity/Codex Semantic Evaluator)  
**Tình trạng pháp lý & nghiệm thu:** Báo cáo đánh giá kỹ thuật tự động; **chưa qua kiểm duyệt hay nghiệm thu bởi chuyên gia nhân sự / người dùng cuối**. Không thực hiện sửa đổi mã nguồn hoặc dữ liệu trong lượt này.

---

## 1. Kết luận chung về Chất lượng Thực tế

Trái ngược với nhận định sơ bộ ban đầu dựa trên tỷ lệ "có ngữ cảnh" (89/98 câu có context = 90.8%), kết quả đánh giá ngữ nghĩa chuyên sâu trên toàn bộ 113 câu hỏi độc lập cho thấy:

1. **Độ chính xác thực tế trên các câu hỏi có đáp án (Supported Accuracy):** Đạt **83.67% (82/98)** câu trả lời đúng và đầy đủ.
2. **Có 3 ca lỗi nghiêm trọng (Critical Errors - 3.06%):**
   - `holiday_booking_vi`: Trả lời sai hệ thống đăng ký kỳ nghỉ phép thành "Hệ thống DMS" (thay vì HiBob), trích dẫn sai sang chính sách nghỉ ốm.
   - `counselling_budget_en` & `counselling_budget_vi`: Tuyên bố sai rằng tài liệu không đề cập đến việc tự chọn chuyên gia trị liệu, tước bỏ quyền lợi hỗ trợ £360/năm của nhân viên.
3. **Có 1 ca trả lời đúng một phần (Partial Correct - 1.02%):** `lost_client_vi` nêu đúng vai trò của Delivery Manager nhưng lại mâu thuẫn khi khẳng định Business Operations Team là bên vô hiệu hóa laptop khách hàng.
4. **Có 12 ca từ chối nhầm (False Abstentions - 12.24%):**
   - 9 ca từ chối kỹ thuật (used_context=False): Trong đó có 4 ca mô hình đã trả lời đúng nhưng bị bộ lọc `answer_checks` chặn oan do lỗi kiểm soát số (`uncited_numeric_claim`); 3 ca bị chặn bởi `coverage_gate`; 2 ca do lỗi retrieval/embedding.
   - 3 ca từ chối dưới dạng văn bản (used_context=True): `income_percentage_vi`, `life_amount_vi`, `paternity_duration_vi` do retrieval kéo nhầm chunk lân cận dẫn đến việc LLM báo không có thông tin.
5. **Xử lý câu ngoài phạm vi (Unsupported):** Đạt **100% (15/15)**. Hệ thống từ chối hoặc hỏi làm rõ chính xác đối với các yêu cầu không có trong sổ tay nội bộ (mua xe ô tô, du thuyền, trợ cấp nhà ở tại London, quy định BHXH Việt Nam...).
6. **Độ chính xác trích dẫn (Citation Accuracy):**
   - 100% chỉ số trích dẫn hợp lệ về mặt cấu trúc (không có trỏ ngoài phạm vi nguồn).
   - **95.74% (180/188)** chỉ số trích dẫn đúng ngữ nghĩa. 8 trích dẫn sai ngữ nghĩa tập trung ở các ca có lỗi hallucination hoặc nhầm file.

---

## 2. Bảng tổng hợp Chỉ số Nghiệm thu

| Chỉ số | Tử số / Mẫu số | Tỷ lệ (%) | Định nghĩa & Ghi chú |
| :--- | :---: | :---: | :--- |
| **Đúng & Đầy đủ (Supported)** | 82 / 98 | **83.67%** | Trả lời đầy đủ, chính xác điều kiện và số liệu |
| **Đúng một phần (Partial)** | 1 / 98 | **1.02%** | Nêu đúng ý chính nhưng còn mâu thuẫn nhẹ (`lost_client_vi`) |
| **Trả lời sai (Incorrect)** | 3 / 98 | **3.06%** | Khẳng định sai lệch chính sách (`holiday_booking_vi`, `counselling_budget_en/vi`) |
| **Từ chối nhầm (False Abstention)** | 12 / 98 | **12.24%** | Có bằng chứng trong nguồn nhưng không trả lời được |
| **Xử lý đúng Ngoài phạm vi** | 15 / 15 | **100.00%** | Từ chối hoặc hỏi làm rõ chuẩn xác câu hỏi ngoài phạm vi |
| **Lỗi nghiêm trọng (Critical)** | 3 / 113 | **2.65%** | Thay đổi quyền lợi, số tiền hoặc quy trình thực hiện |
| **Độ chính xác Citation ngữ nghĩa** | 180 / 188 | **95.74%** | Chỉ tính trên các khẳng định có gắn citation |
| **Đầy đủ bằng chứng trong Context** | 83 / 98 | **84.69%** | Ngữ cảnh cuối chứa trọn vẹn bằng chứng cần thiết |
| **Ca cần chuyên gia xét (Needs Review)**| 0 / 113 | **0.00%** | Không có câu hỏi nào bị mâu thuẫn nguồn cần loại bỏ |

---

## 3. Phân tích So sánh Tiếng Anh vs Tiếng Việt

| Tiêu chí | Tiếng Anh (EN - 51 câu) | Tiếng Việt (VI - 62 câu) | Nhận xét |
| :--- | :---: | :---: | :--- |
| **Supported Cases** | 44 | 54 | Tổng 98 câu hỏi được hỗ trợ |
| **Đúng & Đầy đủ** | 36 (81.82%) | 46 (85.19%) | Tiếng Việt có tỷ lệ đúng nhỉnh hơn nhờ các câu hỏi mới bổ sung |
| **Lỗi nghiêm trọng** | 1 (`counselling_budget_en`) | 2 (`holiday_booking_vi`, `counselling_budget_vi`) | Tiếng Việt gặp lỗi nhầm lẫn thuật ngữ quy trình (DMS vs HiBob) |
| **Từ chối nhầm** | 7 (15.91%) | 5 (9.26%) | Tiếng Anh bị answer_checks chặn nhiều hơn do định dạng số |
| **Unsupported Cases** | 7 (100% đúng) | 8 (100% đúng) | Cả hai ngôn ngữ đều từ chối rất tốt các câu hỏi bịa đặt |

---

## 4. Lịch sử Thu thập & Retry

- **Tổng số câu hỏi:** 113 / 113 thu thập thành công (0 lỗi HTTP cuối cùng).
- **Lịch sử gián đoạn:** 71 lần retry ghi nhận trên 43 câu hỏi:
  - 70 lần do lỗi giới hạn tần suất gọi LLM (`HTTP 429 - llm_rate_limited`).
  - 1 lần do sự cố kết nối cơ sở dữ liệu đồ thị tạm thời (`HTTP 503 - graph_unavailable`).
- **Cơ chế phục hồi:** Evaluator đã lưu checkpoint và tự động thử lại thành công 113/113 câu hỏi mà không làm mất trạng thái dữ liệu.

---

## 5. Kế hoạch và Thứ tự Khắc phục Đề xuất

### Ưu tiên 1 (P1): Khắc phục lỗi sai khẳng định và sai Citation
1. **Sửa quy trình đặt nghỉ phép (`holiday_booking_vi`):**
   - Chặn hallucination gán hệ thống quản lý nhân sự giữa các tài liệu.
   - Thêm alias liên kết "đặt kỳ nghỉ / book holiday" với `taking_holiday.md` và `HiBob`.
2. **Sửa lỗi bỏ sót chunk "Other options" (`counselling_budget_en/vi`):**
   - Mở rộng logic ghép ngữ cảnh của tài liệu ngắn để luôn lấy kèm các section anh em trong cùng một tài liệu markdown nhỏ.

### Ưu tiên 2 (P2): Giảm thiểu Từ chối nhầm (False Abstentions)
1. **Cải tiến `app/rag/answer_checks.py`:**
   - Xử lý linh hoạt số học tự nhiên khi số đã có trong context.
   - Nhận diện định dạng citation `【N†...】`.
   - Cải tiến `fallback_candidates` để khi model answer bị nghi ngờ vẫn trích xuất được `verified_source_excerpt` thay vì rơi về abstention rỗng.
2. **Điều chỉnh `coverage_gate` trong `app/rag/policy_support.py`:**
   - Không chặn các câu hỏi có yếu tố phủ định hoặc hỏi về đối tượng phụ khi context đã được nạp đầy đủ.
3. **Tối ưu hóa Semantic Embedding:**
   - Cải thiện embedding search cho các từ khóa tiếng Việt như "đánh giá giữa kỳ", "bảo hiểm nhân thọ", "nghỉ thai sản cho cha".

### Ưu tiên 3 (P3): Chuẩn hóa câu trả lời đa đối tượng
- Bổ sung quy tắc trong prompt để phân biệt rạch ròi quy trình xử lý laptop công ty vs laptop khách hàng (`lost_client_vi`).

### Khuyến nghị về Tập kiểm tra kín (Held-out Test Set)
- Giữ nguyên bộ 113 câu hiện tại làm **Regression Suite** cố định, cấm dùng để trực tiếp điều chỉnh ngưỡng hay đưa nguyên văn câu hỏi vào alias.
- Xây dựng riêng một bộ kiểm thử kín gồm **40-50 câu hỏi mới** (chưa từng chạy qua hệ thống) với tỷ lệ cân bằng 50% EN / 50% VI để nghiệm thu độc lập trước khi đưa lên môi trường Production.
