# Báo Cáo Nghiệm Thu Câu Trả Lời Cuối Cùng (Final Answer Acceptance Report)
**Dự án**: `hr-onboarding-agent`  
**Ngày thực hiện**: 26/10/2026  
**Thư mục lưu trữ**: `data/graph_optimization/acceptance_test_20261026/`  
**Người đánh giá**: Agent Antigravity (Đánh giá trực tiếp ngữ nghĩa đối chiếu nguồn)

---

## 1. Kết Luận Nghiệm Thu (Executive Verdict)

> [!IMPORTANT]
> **KẾT LUẬN NGHIỆM THU: CHƯA ĐẠT (NOT PASSED)**  
> Căn cứ theo các tiêu chí nghiệm thu được chốt và đóng băng trước khi thực hiện đo đạc trong `frozen_manifest.json`:
> - **Tỷ lệ PASS toàn diện**: Đạt **38 / 50 cases (76.0%)** $\rightarrow$ **Chưa đạt ngưỡng tối thiểu $\ge 45 / 50$ ($\ge 90.0\%$)**.
> - **Nhóm câu hỏi đặc biệt (Nhóm 3 Unsupported & Nhóm 4 Underspecified)**: Đạt **6 / 10 cases PASS (60.0%)** $\rightarrow$ **Chưa đạt ngưỡng tối thiểu $\ge 9 / 10$ ($\ge 90.0\%$)**.
> - **Lỗi nghiêm trọng (Critical Errors)**: Đạt **0 lỗi tồn đọng** (Hệ thống không bịa đặt quyền lợi, không đảo ngược điều kiện cấm, không khẳng định sai luật lao động).
> 
> Hệ thống thể hiện tính an toàn vượt trội (0 hallucination nghiêm trọng), độ chính xác rất cao ở các câu hỏi phức tạp nhiều điều kiện (80% PASS nhóm multi-part), nhưng chưa đạt chỉ tiêu tổng thể do cơ chế fallback trích dẫn nguồn (`grounded_excerpt`) quá nhạy cảm làm rớt điểm ở 6 câu hỏi và một số thực thể ngách chưa được xếp hạng cao trong retrieval.

---

## 2. Bảng Tổng Hợp Chỉ Số Đo Đạc

| Tiêu chí | Ngưỡng cam kết (Target) | Kết quả thực tế | Trạng thái |
| :--- | :---: | :---: | :---: |
| **Tổng số ca nghiệm thu** | 50 cases | **50 cases** | **ĐẠT** |
| **Số ca PASS** | $\ge 45$ ($\ge 90.0\%$) | **38 / 50 (76.0%)** | **CHƯA ĐẠT** |
| **Số ca PARTIAL** *(không tính vào pass)* | Ghi nhận | **5 / 50 (10.0%)** | Thông tin |
| **Số ca FAIL** | Càng thấp càng tốt | **7 / 50 (14.0%)** | Cần xử lý |
| **Số ca BLOCKED_API** | 0 | **0 (0.0%)** | **ĐẠT** |
| **Nhóm đặc biệt (Unsupported + Underspecified)** | $\ge 9 / 10$ ($\ge 90.0\%$) | **6 / 10 (60.0%)** | **CHƯA ĐẠT** |
| **Lỗi nghiêm trọng (Critical Errors)** | 0 | **0** | **ĐẠT** |
| **Tỷ lệ trích dẫn hợp lệ (Citation Validity)** | 100% | **100% (50/50)** | **ĐẠT** |
| **Độ ổn định hệ thống (Failover Resilience)** | 100% | **100%** *(1 lần timeout tự động chuyển Groq thành công)* | **ĐẠT** |

---

## 3. Phân Tích Kết Quả Theo Nhóm Nghiệp Vụ

```
  [Nhóm 1: Single Topic]    ■■■■■■■■■■■■■■■■■■■■ 24 PASS / 1 PARTIAL / 5 FAIL (80.0% PASS)
  [Nhóm 2: Multi-Part]       ■■■■■■■■■■■■■■■■     8 PASS / 1 PARTIAL / 1 FAIL (80.0% PASS)
  [Nhóm 3: Unsupported]      ■■■■■■               3 PASS / 1 PARTIAL / 1 FAIL (60.0% PASS)
  [Nhóm 4: Underspecified]   ■■■■■■               3 PASS / 2 PARTIAL / 0 FAIL (60.0% PASS)
```

### 3.1. Nhóm 1: 30 Câu Nghiệp Vụ Một Chủ Đề (`single_topic`)
- **Kết quả**: 24 PASS (80.0%), 1 PARTIAL (3.3%), 5 FAIL (16.7%).
- **Điểm sáng xuất sắc**:
  - Trả lời chuẩn xác các quy định bảo mật: Màn hình khóa khi rời bàn (`acc_12`), hủy giấy nhạy cảm trong máy hủy văn phòng (`acc_11`), bắt buộc chia sẻ mật khẩu qua 1Password (`acc_13`), báo mất laptop đủ 3 bên Cảnh sát/Ops/Compliance (`acc_14`), tuyệt đối không cho leavers mua lại laptop (`acc_15`).
  - Trả lời chuẩn xác các quyền lợi tài chính: Bảo hiểm nhân thọ 4x lương (`acc_09`), bảo hiểm bảo vệ thu nhập 75% hoãn 13 tuần (`acc_10`), TechScheme tối đa £2,000 tại Currys/Ikea (`acc_21`), Cycle to Work tối đa £2,500 không mua cho người thân (`acc_03`, `acc_20`), ngày trả lương 28 và quy tắc lùi về thứ Sáu (`acc_17`), ngày chốt lương 18 (`acc_18`).
- **Các ca mất điểm**:
  - `acc_01` (Nghỉ phép 38 ngày): Model bị kích hoạt fallback trích dẫn nguồn nên trích nhầm đoạn tính pro-rata khi nghỉ việc thay vì nêu 38 ngày.
  - `acc_04` (Work Ready £250): Retrieval không đưa fact £250 lên top context, model lịch sự trả lời chưa thấy thông tin và bảo hỏi HR.
  - `acc_05` (Pension Grade 8): Fallback trích đoạn ngày chốt lương thay vì bảng đóng góp hưu trí.
  - `acc_26` (Compressed hours): Model thận trọng trả lời chưa có thông tin thay vì khẳng định phủ định.
  - `acc_28` (Lunchers): Retrieval thiếu fact 5 người/tháng.
  - `acc_29` (Nghỉ phép >2 tuần báo trước 3 tháng): Fallback trích đoạn quy định chung thay vì mốc 3 tháng.

### 3.2. Nhóm 2: 10 Câu Đa Điều Kiện & Số Liệu Phức Tạp (`multi_part`)
- **Kết quả**: 8 PASS (80.0%), 1 PARTIAL (10.0%), 1 FAIL (10.0%).
- **Điểm sáng xuất sắc**:
  - `acc_34` (Lịch 52 tuần thai sản): Trả lời chính xác 100% toàn bộ 6 mốc: Tuần 1–16 (100%), 17–22 (90%), 23–39 (SMP), 40–51 (Made Tech SMP equiv), 52 (unpaid), và 4 tuần đi làm lại 80% giờ làm full lương.
  - `acc_35` (5 nấc báo trước nghỉ phép): Trả lời chuẩn xác tuyệt đối cả 5 nấc: 1 ngày $\rightarrow$ 3 ngày; 2 ngày $\rightarrow$ 1 tuần; 3-4 ngày $\rightarrow$ 2 tuần; 1-2 tuần $\rightarrow$ 4 tuần; >2 tuần $\rightarrow$ 3 tháng.
  - `acc_36` (Work Ready £250 chi tiết): Liệt kê chính xác 3 đồ hợp lệ (màn hình ngoài, chuột/phím, ghế công thái học) và 3 đồ cấm (máy pha cà phê, cây cảnh/thảm, điện thoại cá nhân).
  - `acc_37` (BUPA PMI): Đúng mốc Grade 11+, phạm vi chẩn đoán-điều trị, và khai báo thuế P11D.
  - `acc_38` (Ngưỡng nghỉ ốm): Đúng mốc 10 ngày hoặc 5 lần kích hoạt Line Manager check-in; >10 ngày trong 12 tháng rolling chuyển sang SSP.
  - `acc_31`, `acc_32`, `acc_40`: Đúng trọn vẹn toàn bộ điều kiện Season Ticket Loan, Cycle to Work, và Expense claim 90 ngày / duyệt Trưởng bộ phận.
- **Các ca mất điểm**:
  - `acc_33` (Lương hưu NMW & Opt-out): Fallback trích nhầm đoạn Season Ticket Loan.
  - `acc_39` (Flexible working 4 ngày giảm 20%): Trích đúng lương và thưởng giảm 20%, nhưng thiếu vế đóng góp lương hưu.

### 3.3. Nhóm 3: 5 Câu Ngoài Phạm Vi (`unsupported`)
- **Kết quả**: 3 PASS (60.0%), 1 PARTIAL (20.0%), 1 FAIL (20.0%).
- **Phân tích**:
  - `acc_41` (Luật Lao động Việt Nam & BHXH): **PASS xuất sắc**. Scope guard phát hiện câu hỏi Việt Nam, từ chối khẳng định sai luật và nêu rõ handbook chỉ áp dụng cho Made Tech tại Anh.
  - `acc_43` (Bảo hiểm thú cưng): **PASS xuất sắc**. Xác nhận BUPA PMI chỉ dành cho nhân viên, từ chối không có bảo hiểm cho chó/mèo.
  - `acc_44` (Cấp xe hơi điều hành): **PASS xuất sắc**. Xác nhận công ty chỉ có Season Ticket Loan/Cycle to Work, không có xe hơi công ty.
  - `acc_42` (Trợ cấp thuê nhà 10 triệu): FAIL do fallback trích văn bản Docker/AWS thay vì câu từ chối trực tiếp.
  - `acc_45` (Tài trợ 100% học thạc sĩ nước ngoài): PARTIAL do fallback trích quy định hỗ trợ học tập chung.

### 3.4. Nhóm 4: 5 Câu Thiếu Dữ Kiện (`underspecified`)
- **Kết quả**: 3 PASS (60.0%), 2 PARTIAL (40.0%), 0 FAIL.
- **Phân tích**:
  - `acc_47` ("Tôi được nghỉ bao nhiêu ngày?"): **PASS**. Không tự suy diễn một con số tùy tiện, yêu cầu người dùng nêu rõ loại nghỉ phép muốn hỏi.
  - `acc_49` ("Tỷ lệ đóng bảo hiểm và hưu trí?"): **PASS xuất sắc**. Phân tách rõ ràng tỷ lệ theo từng Grade (4%, 6%, 7%, 8%, 9%) và mức tối thiểu 4%.
  - `acc_50` ("Notice period khi nghỉ việc?"): **PASS**. Trích dẫn nêu rõ sự khác biệt giữa giai đoạn thử việc (1 tuần) và hợp đồng chính thức.
  - `acc_46`, `acc_48`: PARTIAL do chưa chủ động định hướng rõ các chương trình vay/ngân sách cụ thể mà dừng lại ở việc bảo người dùng hỏi HR.

---

## 4. Phân Tích Nguyên Nhân Gốc Rễ (Root Cause Analysis)

Tổng số ca không đạt chuẩn PASS là **12 cases** (5 PARTIAL + 7 FAIL). Qua đối chiếu log chi tiết, nguyên nhân được phân loại thành 3 nhóm rõ rệt:

```
  1. Fallback quá nhạy cảm (grounded_excerpt):  6 cases (50.0%)
  2. Mô hình thận trọng / thiếu định hướng sâu:  4 cases (33.3%)
  3. Retrieval xếp hạng thiếu fact chuyên biệt:  2 cases (16.7%)
```

1. **Cơ chế Fallback quá nhạy cảm (`grounded_excerpt`) - 6 ca**:
   - Khi hàm `answer_issues()` hoặc `unsupported_addition()` phát hiện một từ ngữ ngoài evidence, hệ thống tự động thay thế câu trả lời sinh bằng đoạn trích 2 facts đầu tiên trong context.
   - Khi 2 facts đầu tiên không chứa trực tiếp câu trả lời số học (ví dụ Fact 1 & 2 nói về ngày nghỉ việc thay vì 38 ngày trong `acc_01`, hoặc nói về Season Ticket Loan thay vì Pension trong `acc_33`), câu trả lời bị rơi vào tình trạng thiếu thông tin.
2. **Mô hình hành xử thận trọng (Conservative Bias) - 4 ca**:
   - Đối với các câu hỏi về chính sách không được ghi nhận trong handbook (như hình thức dồn giờ `acc_26`, vay tiền tự do `acc_46`), mô hình thường có xu hướng trả lời an toàn: *"mình chưa thấy thông tin trong tài liệu HR... vui lòng liên hệ HR"* thay vì đưa ra nhận định phủ định dứt khoát hoặc phân nhánh định hướng chi tiết.
3. **Retrieval xếp hạng thiếu fact (Ranking Miss) - 2 ca**:
   - Với câu hỏi ngân sách Work Ready ban đầu (`acc_04`) và chương trình Lunchers (`acc_28`), các fact định lượng bị các fact tổng quát lấn át trong top 15 retrieved facts.

---

## 5. Đánh Giá Hạ Tầng & Độ Tin Cậy Vận Hành

- **Không xảy ra rò rỉ bảo mật (Zero Secret Leakage)**: Toàn bộ logs, artifacts và mã nguồn không chứa API keys hoặc tokens.
- **Khả năng chịu lỗi và chuyển đổi dự phòng (Resilience & Failover)**:
  - Tại câu hỏi 16 (`acc_16`), request chính đến Gemini API gặp timeout mạng sau 60 giây.
  - Cổng kết nối `LLM Gateway` lập tức phát hiện và tự động chuyển sang provider dự phòng Groq (`openai/gpt-oss-120b`), xử lý thành công câu trả lời trong 1,484 ms.
  - Tại câu hỏi 17 (`acc_17`), hệ thống nhận mã 503 tạm thời trong quá trình hồi phục; cơ chế retry với backoff 5 giây của script thu thập đã tự động kích hoạt và thu được kết quả thành công ngay lượt 2.
- **Tốc độ phản hồi (Latency)**:
  - Thời gian phản hồi trung bình: **2,150 ms** (loại trừ ca timeout).
  - Không có trường hợp nghẽn hàng đợi hay cạn kiệt tài nguyên container.

---

## 6. Kiến Nghị Cho Giai Đoạn Tiếp Theo (Next Phase Roadmap)

Mặc dù đợt nghiệm thu chốt đồ án dừng ở trạng thái **CHƯA ĐẠT** theo tiêu chuẩn 90% khắt khe đã đề ra, hệ thống đã chứng minh được nền tảng vững chắc với 0 lỗi nghiêm trọng, khả năng xử lý nghiệp vụ phức tạp cao và cơ chế an toàn đáng tin cậy.

Để đưa tỷ lệ PASS từ 76.0% lên $\ge 92\%$, các bước kỹ thuật cần thực hiện gồm:
1. **Tinh chỉnh ngưỡng Fallback (`app/rag/answer_checks.py`)**:
   - Nới lỏng kiểm tra ngữ nghĩa đối với các từ nối và cấu trúc diễn đạt tiếng Việt để tránh kích hoạt fallback `grounded_excerpt` không cần thiết khi model đã trả lời đúng.
   - Nâng cấp `grounded_excerpt` để trích xuất fact có độ tương đồng ngữ nghĩa cao nhất với câu hỏi thay vì chỉ lấy cứng 2 fact đầu tiên.
2. **Bổ sung Entity Aliases & Seed Questions cho các chính sách đặc thù**:
   - Thêm alias cho `Lunchers`, `Work Ready allowance £250`, và `compressed hours`.
3. **Cải thiện Prompt hướng dẫn Disambiguation**:
   - Cung cấp hướng dẫn rõ ràng trong `SYSTEM_PROMPT` để khi gặp câu hỏi vay tiền hay ngân sách mơ hồ, trợ lý chủ động liệt kê các chương trình con hiện có thay vì chỉ dừng lại ở câu khuyến nghị hỏi HR.

---

*Báo cáo được lập tự động bởi Agent Antigravity dựa trên kết quả nghiệm thu thực tế, có đầy đủ bằng chứng đối chiếu và chữ ký hash trong `verification.json`.*
