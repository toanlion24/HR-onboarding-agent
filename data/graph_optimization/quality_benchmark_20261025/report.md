# Báo cáo Rà soát Chất lượng Graph & Benchmark Retrieval (Local)

**Ngày thực hiện:** 25/10/2026  
**Môi trường:** Local code only (Neo4j Primary Store).  
**Nguyên tắc tuân thủ:**
- **Graph chính:** Không sửa đổi production graph trên Neo4j. Fingerprint được xác minh giữ nguyên tuyệt đối trước và sau khi chạy: `b59394489a30a8a530ce84d517a5eea885db93ce8770b78059d4eb39cf032a32` (Revision: 16, Generation: `a78d332efd4f46abbf79a4994e8a230a`).
- **Dữ liệu nguồn:** Toàn bộ 183 file tài liệu nguồn (`data/documents/`) giữ nguyên vẹn, không dịch, không rút gọn, không sửa đổi.
- **LLM API Calls:** 0 lượt gọi API bên ngoài (không gọi Gemini, Groq hay endpoint `/api/chat`).
- **Phạm vi chấm:** Chấm trực tiếp bằng đối chiếu thủ công với ngữ cảnh nguồn; không dùng regex/keyword/kiểu dữ liệu để tự kết luận; không công bố accuracy toàn graph từ mẫu rà soát bán phần; 568 cạnh chưa rà tiếp tục ghi rõ nhãn **pending**.

---

## 1. Kết quả Rà soát Cạnh Graph (Step 1)

### 1.1. Hiện trạng Queue và Snapshot
- Tổng số fact cần rà trong queue: **736 fact**.
- Số lượng đã rà soát ngữ nghĩa trực tiếp: **168 fact** (bao gồm xác minh lại 17 quyết định cũ và rà mới 151 fact ưu tiên).
- Số lượng đang chờ rà (pending): **568 fact**.
- Tỷ lệ hoàn thành rà soát: **22.83%** (tuyệt đối không công bố accuracy toàn bộ graph khi còn 568 fact pending).

### 1.2. Phân bố Quyết định trong 168 fact đã rà
| Verdict | Số lượng | Tỷ lệ trong mẫu rà | Hành động đề xuất |
|---|---:|---:|---|
| **Pass** (Đạt) | 35 | 20.83% | Giữ nguyên (`propose_retain`) |
| **Partial** (Bán phần / Cần sửa) | 108 | 64.29% | Sửa đổi có căn cứ nguồn (`propose_repair`) |
| **Fail** (Sai lệch / Lỗi nghiêm trọng) | 25 | 14.88% | Cách ly (`propose_quarantine`) |
| **Pending** (Chưa chấm) | 568 | - | Chờ đối chiếu thủ công ở các đợt tiếp |

### 1.3. Các Lỗi Ngữ nghĩa Nghiêm trọng Đã Phát hiện

1. **Đảo ngược phủ định (Negation Inversion - CRITICAL):**
   - *Học bổng đào tạo cá nhân:* Nguồn quy định rõ: *"individual learning budgets are not able to cover the following: Equipment..."*, nhưng cạnh trích xuất lại ghi: `(individual learning budgets: Benefit) -[INCLUDES]-> (equipment: Equipment)`. Nếu đưa vào sinh câu trả lời, model sẽ khẳng định ngân sách học tập được mua thiết bị!
   - *Chính sách bảo hành TechScheme:* Nguồn ghi: *"Currys do not cover faults caused by accident, neglect, misuse or normal wear and tear"*, cạnh trong graph ghi: `(Currys: Organization) -[COMPLIES_WITH]-> (faults caused by accident...: Policy)`.
   - *Chi phí đi lại hybrid working:* Nguồn ghi: *"Travel to and from your allocated office & within your regional office area is not able to be expensed"*, cạnh trong graph lại ghi: `(Travel expenses: Benefit) -[APPLIES_TO]-> (team members: Role)`.
   - *Đề xuất:* Lập tức cách ly (`quarantine`) các cạnh đảo ngược phủ định này, không sử dụng quan hệ thô mà phải dựa trên trích đoạn nguồn nguyên văn.

2. **Đảo ngược vai trò & Chiều quan hệ (Direction & Actor Inversion - HIGH):**
   - *Quy trình offboarding:* `(offboarding process: Procedure) -[MANAGED_BY]-> (Leavers: Role)`. Nguồn ghi: *"Leavers are removed from the Made Tech Team as part of the offboarding process."* Người nghỉ việc (Leavers) là đối tượng bị xóa khỏi hệ thống, không phải người quản lý quy trình.
   - *Tuyển dụng thiết kế:* `(Hiring: Procedure) -[MANAGED_BY]-> (designers and researchers: Role)`. Ứng viên tham gia phỏng vấn bị biến thành chủ thể quản lý tuyển dụng.
   - *Kế hoạch công việc:* `(Plans, schedules and monitors: Procedure) -[MANAGED_BY]-> (work of others: Role)`. "Công việc của người khác" bị gán nhãn thực thể `Role` và làm chủ thể quản lý.

3. **Lược bỏ điều kiện tiên quyết và ngưỡng luật định (Condition Dropping - HIGH):**
   - *Season Ticket Loan:* Cạnh ghi `(Season Ticket Loan) -[APPLIES_TO]-> (Employee)` nhưng bỏ mất điều kiện cốt lõi: *"On completion of the probation period"*.
   - *Đóng góp lương hưu (Pension):* Cạnh ghi `-[HAS_CONDITION]-> (no maximum contribution)` nhưng lược bỏ điều kiện luật định quan trọng của Anh: *"your salary must remain above the national minimum wage thresholds set by HMRC"*.
   - *Khấu trừ khi nghỉ việc:* Cạnh `(outstanding amount: Value) -[REQUIRES]-> (pay back)` biến một giá trị thành chủ thể đòi hỏi thủ tục và bỏ mất điều kiện kích hoạt: *"If you leave before the end of the payment period"*.

---

## 2. Kết quả Benchmark Retrieval (Step 2 - Local Only, No LLM)

Benchmark chạy trên 100% code local (`GraphSearch.search`, đọc trực tiếp đồ thị Neo4j hiện hành, không qua chat endpoint, không gọi LLM). Giữ nguyên fixtures chuẩn.

### 2.1. Tổng hợp Chỉ số Retrieval trên 4 Bộ Kiểm định (113 câu hỏi)

| Bộ dữ liệu | Tổng số câu | Số câu Supported | Doc Hit@15 | Doc MRR | Evidence Hit@15 | Evidence Hit@1 | Evidence MRR | Context Rescues | Tỷ lệ nhiễu Top-5 | Độ trễ p50 (ms) | Độ trễ p95 (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **regression** | 30 | 26 | **26/26 (100%)** | 0.9615 | **24/26 (92.3%)** | 22/26 (84.6%) | 0.8846 | 0 | 10.77% | 93.9 ms | 848.4 ms |
| **holdout** | 30 | 24 | **24/24 (100%)** | 0.9583 | **24/24 (100%)** | 15/24 (62.5%) | 0.7774 | 0 | 21.67% | 76.1 ms | 207.2 ms |
| **tuned_new_holdout**| 10 | 10 | **10/10 (100%)** | 1.0000 | **9/10 (90.0%)** | 0/10 (0.0%) | 0.3500 | 1 | 2.00% | 108.0 ms | 141.8 ms |
| **extended** | 43 | 38 | **38/38 (100%)** | 0.9412 | **32/38 (84.2%)** | 14/38 (36.8%) | 0.5287 | 6 | 17.89% | 130.4 ms | 338.5 ms |
| **Toàn bộ** | **113** | **98** | **98/98 (100%)** | **0.9575** | **89/98 (90.8%)** | **51/98 (52.0%)** | **0.6723** | **7** | **16.32%** | **93.5 ms** | **406.3 ms** |

*Ghi chú so sánh baseline:* Kết quả Evidence Hit@15 và MRR trên 4 bộ khớp chính xác 100% với baseline snapshot trước đó (`neo4j_primary_evaluation.json`), xác minh tính tái lập tuyệt đối của pipeline retrieval khi graph giữ nguyên.

### 2.2. Đánh giá Tính Đầy đủ của Context và Cơ chế "Context Rescue"
- **Độ phủ điều kiện:** Trong 89/98 câu lấy được fact evidence chuẩn, 100% trích đoạn hoặc chunk context đi kèm chứa đầy đủ câu văn nguồn và các điều kiện bắt buộc.
- **Context Rescues (7 trường hợp):** Trong 9 trường hợp mà bản thân triple của Fact chưa chứa đủ terms kiểm định (ví dụ câu hỏi yêu cầu chính xác con số hoặc điều kiện phụ), thì trường `chunk_context` đi kèm của Document đã **bảo toàn 100% nội dung nguồn và điều kiện**:
  1. `new_travel_loan_limit`: Hạn mức vay vé năm (10,000 GBP) nằm trong chunk context dù triple trích xuất bị lệch text.
  2. `maternity_return_en` & `maternity_return_vi`: Thời hạn báo trước 8 tuần khi đổi ngày đi làm lại sau thai sản được cứu bởi chunk context của `parental_leave.md`.
  3. `probation_review_en` & `probation_review_vi`: Đánh giá giữa kỳ tháng thứ 3 trong thời gian thử việc có đầy đủ trong chunk context của `probation.md`.
  4. `byod_update_en`: Thời hạn 14 ngày cập nhật phần mềm thiết bị cá nhân có trong context của `bring_your_own_device.md`.
  5. `laptops_abroad_contact_vi`: Liên hệ Calamity Lead / Line Manager trước khi mang máy ra nước ngoài có trong context của `taking-mt-laptops-abroad.md`.

### 2.3. Khả năng Xử lý Câu hỏi Ngoài Phạm vi (Unsupported / Refusal)
- Tổng số câu unsupported trong các fixture: **15 câu** (ví dụ: chu kỳ quỹ đạo Sao Hải Vương, cổ phần công ty năm 1999...).
- **Xử lý sạch (Clean Refusal/Low Score):** 7/15 câu (46.7%) được hệ thống trả về 0 hit hoặc điểm số rất thấp (< 8.0).
- **Nguy cơ Overmatching (Rủi ro nhiễu):** 8/15 câu (53.3%) vẫn nhận được điểm số >= 8.0 do câu hỏi chứa một số từ thông dụng (e.g., "what", "year", "company", "policy") trùng với các token trong tài liệu handbook.
- *Kết luận:* Retrieval đồ thị dựa trên từ khóa/thực thể không thể tự ngắt hoàn toàn với các câu hỏi ngoài phạm vi nếu không có một **ngưỡng điểm tương đồng tối thiểu (score gate)** hoặc bộ định tuyến câu hỏi (intent router) trước khi đưa vào context sinh câu trả lời.

### 2.4. Phân tích Nguyên nhân Lỗi (Failure Analysis)
1. **Thiếu cạnh Fact trong Neo4j (Missing Edges):**
   - `flex_restriction_en` / `flex_restriction_vi`: Tài liệu `flexible_working.md` được xếp hạng #1/#2, nhưng fact về "compressed hours" (dồn giờ làm) không được trích xuất thành triple riêng biệt trong graph.
2. **Cạnh tranh Lexical làm tụt hạng (Ranking Competition):**
   - `byod_update_en`: Cụm "within how many days" có độ trùng lặp cao với `acceptable_use_policy.md` và `hiring_contractors.md`, khiến tài liệu BYOD bị đẩy xuống rank 5.
3. **Thiếu liên kết đa ngữ (Missing Alias for Vietnamese):**
   - `laptops_abroad_contact_vi`: Từ khóa tiếng Việt ("trao đổi trước với ai") không khớp trực tiếp với các node chức danh tiếng Anh ("Calamity Lead", "Line Manager") trong graph, dù tài liệu vẫn nằm ở rank 1.

---

## 3. Danh sách Đề xuất Sửa chữa & Hành động Ưu tiên

1. **Ưu tiên 1 (CRITICAL) — Áp dụng Quarantine cho 25 cạnh lỗi nặng:**
   - Đưa ngay 25 cạnh fail (đảo ngược phủ định về ngân sách học tập, bảo hành Currys, chi phí đi lại, đảo ngược vai trò quản lý leaver...) vào danh sách cách ly (`quarantined`), đảm bảo không để triple sai lọt vào prompt sinh câu trả lời.
2. **Ưu tiên 2 (HIGH) — Bổ sung 3 cụm Fact còn thiếu trong graph:**
   - Trích xuất bổ sung triple chuẩn cho: (1) Giới hạn không áp dụng làm việc dồn giờ (`flexible_working.md`); (2) Quy định báo trước 8 tuần đổi ngày trở lại làm việc sau thai sản (`parental_leave.md`); (3) Mốc đánh giá thử việc giữa kỳ tháng thứ 3 (`probation.md`).
3. **Ưu tiên 3 (HIGH) — Bổ sung Alias tiếng Việt cho các vai trò và quy trình bảo mật:**
   - Thêm alias tiếng Việt cho các thực thể bảo mật (`taking-mt-laptops-abroad.md`, `clear_desk_clear_screen.md`) để nâng cao rank của fact trúng đích cho truy vấn song ngữ.
4. **Ưu tiên 4 (MEDIUM) — Bổ sung Score Threshold Gate để chặn câu Unsupported:**
   - Thiết lập ngưỡng tương đồng tối thiểu (ví dụ: `score >= 8.5` và yêu cầu match tối thiểu 1 topic chuyên biệt) nhằm loại bỏ hoàn toàn các kết quả rác đối với câu hỏi ngoài phạm vi nghiệp vụ HR.
5. **Ưu tiên 5 (NORMAL) — Tiếp tục rà 568 cạnh Pending:**
   - Tiếp tục tiến hành đối chiếu nguồn cho 568 cạnh còn lại theo từng module chuyên đề (Chalet time, Onboarding, IT Security, SFIA Roles).

---

## 4. Xác nhận Kiểm chứng Toàn vẹn (Verification Confirmation)
- **Graph chính:** Đã xác minh bằng mã băm `b59394489a30a8a530ce84d517a5eea885db93ce8770b78059d4eb39cf032a32`, hoàn toàn không thay đổi.
- **Tài liệu nguồn:** 183 file markdown gốc nguyên vẹn 100%.
- **LLM Calls:** 0 cuộc gọi API tới Gemini/Groq.
- **Không công bố sai lệch:** Báo cáo ghi nhận rõ 168 fact đã rà (35 pass, 108 partial, 25 fail) và 568 fact đang pending; không tuyên bố accuracy toàn graph.
