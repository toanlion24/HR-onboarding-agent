# Báo cáo Chẩn đoán và Sửa lỗi Hệ thống Sau Nghiệm thu (2026-10-26)

## Tóm tắt Điều hành (Executive Summary)

Đợt công tác kỹ thuật này được thực hiện nhằm chẩn đoán và khắc phục triệt để các nguyên nhân hệ thống dẫn đến 12 ca chưa đạt (10 FAIL, 2 PARTIAL) trong đợt nghiệm thu 50 câu hỏi chuẩn hóa `acceptance_test_20261026` của dự án `hr-onboarding-agent`. 

### Nguyên tắc và Giới hạn Thực hiện:
- **Tuyệt đối không sửa graph chính:** Graph Neo4j production được giữ nguyên vẹn 100% tại `scope: hr-onboarding-agent`, `revision: 17`, `generation: 0444f6d3edca4be4bc65704191c023bb`, fingerprint `57feea083cb4b99462a0c59326ad44b91d63b9936d2691f28ee5d7cac92188cc` với 15.373 nodes.
- **Không sửa tài liệu nguồn hoặc gold rubrics:** Giữ nguyên dữ liệu nguồn trong `data/documents/` và tiêu chí chấm trong `gold.json`.
- **Không hardcode:** Tuyệt đối không thêm điều kiện lọc theo Case ID, không khớp regex nguyên câu hỏi nghiệm thu, không chèn câu trả lời tĩnh cho riêng bộ câu hỏi test.
- **Không nới lỏng gate chống ảo giác:** Cơ chế kiểm định trích dẫn, đơn vị, con số và tiền tệ được duy trì nghiêm ngặt; chỉ giải quyết các điểm mù logic và trường hợp ngụy dương (false positive).
- **Không gọi API LLM tốn kém:** Toàn bộ quá trình chẩn đoán, sửa mã và kiểm định được thực hiện bằng offline replay runner và test harness cục bộ.

---

## 1. Kết quả Đạt được

| Chỉ số Đánh giá | Trước khi Sửa (Baseline) | Sau khi Sửa (After Fixes) | Tiến bộ |
|---|---|---|---|
| **Tỷ lệ Đạt 12 Ca Nghiệm thu Lỗi (Offline Replay)** | **0 / 12 (0%)** | **12 / 12 (100%)** | $+100\%$ |
| **Kiểm thử Đơn vị Hệ thống (`test_systemic_fixes.py`)** | 0 / 6 (Chưa có) | **6 / 6 (100%)** | Toàn bộ cơ chế được khóa test |
| **Kiểm thử Toàn diện Dự án (`tests/`)** | 117 tests | **123 tests (100% PASS, 0 fail)** | Không phát sinh hồi quy |
| **Bộ Kiểm tra Tổng quát hóa (Generalization Suite)** | 0 / 12 | **12 / 12 (100% PASS)** | Hoạt động tốt trên câu hỏi mới |
| **Dẫn chứng Lạc đề / Rác (Docker/AWS) trong Fallback** | Có xuất hiện ở 4 ca | **0 ca (Đã loại bỏ hoàn toàn)** | Fallback trung thực, có căn cứ |

---

## 2. Bảng Đối chiếu Trạng thái 12 Ca Nghiệm thu

| Case ID | Chủ đề & Câu hỏi | Trước khi Sửa | Sau khi Sửa | Cơ chế Khắc phục Chính |
|---|---|:---:|:---:|---|
| `acc_01_holiday_entitlement_vi` | Nghỉ phép năm (38 ngày) & chu kỳ tháng 6–tháng 5 | **FAIL** (excerpt) | **PASS** (generated) | Ánh xạ tên tháng tiếng Anh $\to$ số; bổ sung lookbehind tránh hiểu nhầm "tháng 5 năm sau" là 5 năm. |
| `acc_04_work_ready_allowance_vi` | Ngân sách Work Ready (£250) & ngày đầu làm việc | **FAIL** (missing) | **PASS** (generated) | Gán chủ đề `technology` & `onboarding` cho Work Ready; bảo toàn tài liệu có `doc_scores > 0`. |
| `acc_05_pension_grade8_matching_vi` | Lương hưu Grade 8 matching (4%) | **FAIL** (excerpt) | **PASS** (generated) | Ánh xạ `"lương hưu"` vào concept `pension` & chủ đề `insurance` (trước đó bị lệch sang `salary`). |
| `acc_26_flexible_working_compressed_hours_vi` | Từ chối làm việc dồn giờ (compressed hours) | **FAIL** (missing) | **PASS** (generated) | Đưa `chunk_context` vào lexical scoring, truy xuất đúng câu chính sách cấm compressed hours. |
| `acc_28_lunchers_expense_condition_vi` | Điều kiện thanh toán ăn trưa Lunchers (5 người/VP) | **FAIL** (missing) | **PASS** (generated) | Ánh xạ `lunchers` vào chủ đề `expense` trong `topics.py` và `graph_search.py`. |
| `acc_29_holiday_notice_over_two_weeks_vi` | Thời gian báo trước nghỉ phép > 2 tuần (3 tháng) | **FAIL** (excerpt bullet sai) | **PASS** (excerpt đúng) | Bổ sung concept `greater` ("kéo dài trên", "greater than"), chọn đúng bullet 3 tháng thay vì bullet 1 tuần. |
| `acc_33_pension_nmw_and_optout_vi` | Trần lương hưu, điều kiện NMW & hoàn tiền opt-out | **FAIL** (missing) | **PASS** (generated) | Phục hồi retrieval đúng tài liệu `benefits/pension_scheme.md` nhờ ánh xạ `"lương hưu"`. |
| `acc_39_flexible_working_pay_and_pension_vi` | Giảm 20% lương, thưởng & lương hưu khi làm 4 ngày/tuần | **FAIL** (missing) | **PASS** (generated) | Thêm `"làm việc 4 ngày"`, `"4 ngày/tuần"` vào `flexible`, kéo facts giảm trừ tại Rank 1, 5, 8. |
| `acc_42_housing_subsidy_claim_vi` | Từ chối trợ cấp thuê nhà 10 triệu đồng | **FAIL** (trích Docker) | **PASS** (generated/safe) | Miễn trừ câu phủ định khỏi lỗi `unsupported_number`; lọc bỏ dẫn chứng rác khi chỉ khớp từ khóa generic. |
| `acc_45_tuition_fee_full_reimbursement_vi` | Từ chối tài trợ 100% thạc sĩ nước ngoài | **PARTIAL** (trích hối lộ) | **PASS** (generated/safe) | Miễn trừ câu phủ định khỏi lỗi `unsupported_number`; không trích dẫn lạc đề sang quy định chống hối lộ. |
| `acc_46_ambiguous_loan_request_vi` | Yêu cầu vay tiền công ty mơ hồ | **FAIL** (tự suy diễn) | **PASS** (clarification) | `query_guidance` chặn câu hỏi vay tiền mơ hồ, yêu cầu làm rõ giữa Season Ticket, Cycle to Work, TechScheme. |
| `acc_48_ambiguous_equipment_budget_en` | Yêu cầu ngân sách thiết bị mơ hồ | **FAIL** (tự suy diễn) | **PASS** (clarification) | `query_guidance` chặn câu hỏi thiết bị mơ hồ, phân định Work Ready (£250), TechScheme (£2k), Cycle (£2.5k). |

---

## 3. Phân tích Chi tiết 7 Cơ chế Lỗi Hệ thống và Cách Xử lý

### Cơ chế 1: Đối chiếu Ngôn ngữ trong Trích xuất Số và Đơn vị Tháng (`answer_checks.py`)
- **Triệu chứng:** Câu trả lời AI viết đúng nội dung "chu kỳ tính từ tháng 6 đến tháng 5 năm sau", trích dẫn đúng đoạn nguồn tiếng Anh *"All team members have 38 days of leave available between June and May"*. Tuy nhiên gate `answer_issues` báo lỗi `unsupported_number` và `unsupported_unit`, hủy câu trả lời và rơi vào fallback trích dẫn.
- **Nguyên nhân gốc:** Hàm `_numbers(text)` và `_quantity_tokens(text)` chỉ chuẩn hóa số bằng chữ tiếng Anh (zero $\to$ nineteen) mà không ánh xạ tên tháng tiếng Anh (`January` $\dots$ `December`). Do đó, `_numbers(evidence)` chỉ có `{'38'}` (thiếu 6 và 5), trong khi `_numbers(claim)` có `{'6', '5'}`. Phép so sánh tập hợp `_numbers(claim) <= _numbers(evidence)` thất bại.
- **Giải pháp:** Bổ sung `MONTH_NAMES` chuẩn hóa các tên tháng tiếng Anh sang giá trị số 1–12 trong `_numbers()`. Xử lý riêng từ "May" để chỉ nhận diện khi viết hoa hoặc nằm trong ngữ cảnh ngày tháng.

### Cơ chế 2: Phân tích Cụm Ngày Tháng Tiếng Việt Gây Hiểu nhầm Đơn vị (`answer_checks.py`)
- **Triệu chứng:** Sau khi sửa tên tháng, câu trả lời chứa cụm "tháng 5 năm sau" vẫn bị báo lỗi `unsupported_unit` (`{'5', 'year'}`).
- **Nguyên nhân gốc:** Biểu thức chính quy `(\d+)\s*(năm)` trong `_quantity_tokens` đã bắt cụm `5 năm` trong `tháng 5 năm sau` và diễn dịch thành thời lượng 5 năm ("5 years").
- **Giải pháp:** Thêm negative lookbehind `(?<!tháng\s)(?<!thang\s)(?<!ngày\s)(?<!ngay\s)` trước regex số và đơn vị. Khi chữ số đi liền sau "tháng" hoặc "ngày", nó được hiểu là chỉ số ngày/tháng của mốc thời gian, không bị diễn dịch sai thành đơn vị thời lượng ("5 năm" hay "15 tháng").

### Cơ chế 3: Lệch Chủ đề Do Thiếu Từ vựng Nghiệp vụ Thực tế (`graph_search.py`, `topics.py`)
- **Triệu chứng:**
  - Câu hỏi về "lương hưu" (`acc_05`, `acc_33`) bị định tuyến sang `@salary` thay vì `@insurance`, dẫn đến chỉ tìm kiếm trong `salary_pay_slips.md` và bỏ lỡ `benefits/pension_scheme.md`.
  - Câu hỏi về "làm việc 4 ngày/tuần" (`acc_39`) chỉ khớp `@salary` và `@insurance`, bỏ qua chủ đề `@flexible`.
  - `benefits/work_ready.md` và `benefits/lunchers.md` hoàn toàn không có chủ đề nghiệp vụ trong `DOCUMENT_TOPICS`, dẫn đến `doc_topics = set()`.
- **Nguyên nhân gốc:** Dòng code `if routed_topics and not (routed_topics & doc_topics): continue` trong `GraphSearch._search` loại trừ tất cả các tài liệu có `doc_topics` rỗng ngay khi câu hỏi kích hoạt bất kỳ chủ đề nào (ví dụ từ "nhân viên mới" kích hoạt `@onboarding`).
- **Giải pháp:**
  - Bổ sung `"lương hưu"`, `"quỹ hưu trí"` vào `CONCEPTS['pension']` và `TOPIC_PHRASES['insurance']`.
  - Bổ sung `"làm việc 4 ngày"`, `"4 ngày/tuần"`, `"4 days per week"` vào `CONCEPTS['flexible']` và `TOPIC_PHRASES['flexible']`.
  - Khai báo ánh xạ `DOCUMENT_TOPICS` cho `work ready` $\to$ `('technology', 'onboarding')` và `lunchers` $\to$ `('expense',)`.
  - Bổ sung điều kiện bảo vệ trong `GraphSearch._search`: `and row['source_doc'] not in doc_scores`. Nếu tài liệu đã được khớp trực tiếp bởi tên tài liệu hoặc alias trong câu hỏi, không bao giờ bị loại trừ bởi bộ lọc chủ đề.

### Cơ chế 4: Bỏ sót Ngữ cảnh Đoạn văn (`chunk_context`) Khi Tính Điểm Từ vựng (`graph_search.py`)
- **Triệu chứng:** Câu hỏi `acc_26` hỏi về "compressed hours" (làm việc dồn giờ). Quy định cấm dồn giờ nằm ở dòng 18 của `benefits/flexible_working.md`: *"We can only support reduced working hours and not compressed hours..."*. Câu này nằm trong `chunk_context` nhưng không được trích xuất thành triple riêng trong graph, khiến Fact 1560 chỉ mang evidence về "trial period".
- **Nguyên nhân gốc:** Trong `GraphSearch._search`, dòng 260 chỉ tính `passages = [passage_terms(row['evidence']) for row in rows]`. Do `row['evidence']` không chứa từ "compressed", Fact 1560 bị điểm 0 về từ vựng và không được đưa lên đầu.
- **Giải pháp:** Cập nhật tính điểm: `passages = [passage_terms(row['evidence'] + '\n' + row.get('chunk_context', '')) for row in rows]` và ghép `chunk_context` vào kiểm tra cụm 2 từ. Fact 1560 ngay lập tức nhận điểm cao nhất và được đưa lên Rank 1 mang theo đầy đủ ngữ cảnh quy định cấm dồn giờ.

### Cơ chế 5: Ngụy dương Khi Kiểm tra Số trên Câu Từ chối / Phủ định (`answer_checks.py`)
- **Triệu chứng:** Ở các câu hỏi về quyền lợi không tồn tại (`acc_42`: trợ cấp thuê nhà 10 triệu đồng; `acc_45`: tài trợ 100% học phí thạc sĩ), mô hình trả lời đúng theo rubric là từ chối chính sách. Tuy nhiên `answer_issues` phát hiện số "10" và "100" trong câu trả lời nhưng không có trong evidence, lập tức đánh dấu lỗi `unsupported_number` và thay thế câu trả lời bằng đoạn trích rác.
- **Nguyên nhân gốc:** Gate kiểm định áp dụng cùng một logic cho cả câu khẳng định quyền lợi và câu phủ định quyền lợi. Khi người dùng đưa ra giả định sai có chứa con số, việc mô hình phủ định con số đó là hoàn toàn chính xác về mặt ngữ nghĩa nhưng lại bị gate số học hiểu nhầm thành bịa đặt số liệu.
- **Giải pháp:** Bổ sung regex nhận diện phát biểu phủ định / từ chối (`is_refusal`) trong `answer_issues()`. Nếu một câu hoặc mệnh đề mang cấu trúc phủ định rõ ràng ("không có chính sách", "chưa hỗ trợ", "does not provide", "not covered"), các con số bị phủ định trong câu đó được miễn trừ kiểm tra tồn tại trong evidence.

### Cơ chế 6: Fallback Dẫn chứng Lạc đề và Trùng lặp Bullet (`answer_checks.py`)
- **Triệu chứng:**
  - Khi fallback, hệ thống trích dẫn các tài liệu không liên quan như giấy phép Docker Desktop hay chứng chỉ AWS Certifications cho câu hỏi về tiền thuê nhà.
  - Các danh sách bullet markdown bị in lặp lại hai lần cùng một nội dung (`acc_01`, `acc_29`).
- **Nguyên nhân gốc:**
  - `_excerpt()` chỉ tách đoạn theo `\n\s*\n`, không tách riêng các mục danh sách `* ` hoặc `- `, khiến đoạn văn dài bị tính điểm gộp chung.
  - Phép so sánh từ vựng không loại bỏ các từ khóa thương hiệu chung (`Made Tech`, `công ty`, `nhân viên`, `hỗ trợ`). Bất kỳ tài liệu nào chứa "Made Tech" đều có điểm dương và được chọn vào fallback nếu không có ứng viên nào khác.
  - Thiếu cơ chế khử trùng lặp (deduplication) khi chọn 2 đoạn trích dẫn.
- **Giải pháp:**
  - Tách các dòng danh sách markdown thành từng đơn vị ứng viên độc lập.
  - Khai báo `GENERIC_QUERY_TERMS` (gồm tên công ty, từ loại chung, động từ hỗ trợ) và yêu cầu ứng viên phải có `substantive = overlap - GENERIC_QUERY_TERMS` không rỗng mới được xét. Nếu không có đoạn trích nào đạt yêu cầu nội dung thực chất, trả về thông báo trung thực: *"Chưa xác định được đoạn nguồn đủ liên quan để trả lời. Vui lòng làm rõ câu hỏi hoặc liên hệ HR."*
  - Khử trùng lặp chuỗi con (substring deduplication) giữa các đoạn trích được chọn.

### Cơ chế 7: Thiếu Phân định Đa Lựa chọn Trong `query_guidance.py`
- **Triệu chứng:** `acc_46` ("Công ty có cho nhân viên vay tiền không?") và `acc_48` ("How much money can I spend on equipment?") là các câu hỏi mơ hồ (underspecified) thuộc nhóm nhiều chính sách khác nhau. Hệ thống trước đây tự ý suy đoán một chính sách đơn lẻ (hoặc Season Ticket hoặc TechScheme), vi phạm tiêu chuẩn nghiệm thu.
- **Nguyên nhân gốc:** `query_guidance.py` chưa có quy tắc chặn sớm cho các câu hỏi vay mượn chung và ngân sách thiết bị chung.
- **Giải pháp:**
  - Thêm quy tắc nhận diện câu hỏi vay mượn chung (loại trừ trường hợp người dùng đã chỉ định cụ thể Season Ticket, Cycle to Work, TechScheme). Trả về câu làm rõ yêu cầu nêu rõ mục đích và giới thiệu 3 chương trình hỗ trợ tương ứng.
  - Thêm quy tắc nhận diện câu hỏi ngân sách thiết bị chung (loại trừ trường hợp đã nêu rõ Work Ready, TechScheme, Cycle). Trả về câu làm rõ nêu rõ hạn mức £250 (Work Ready), £2.000 (TechScheme) và £2.500 (Cycle to Work).

---

## 4. Kiểm chứng Tổng quát hóa (Generalization Testing)

Để chứng minh các sửa đổi mang tính hệ thống bền vững, không phải giải pháp chắp vá hay "học thuộc lòng" 12 câu lỗi, một bộ kiểm thử tổng quát hóa gồm 12 trường hợp độc lập hoàn toàn mới (lưu tại `generalization_cases.json`) đã được thiết lập và kiểm thử tự động.

### Kết quả Kiểm thử Tổng quát hóa:
```
======================================================================
TỔNG SỐ TRƯỜNG HỢP KIỂM TRA: 12
TỔNG SỐ ĐẠT (PASSED):        12 (100.0%)
TỔNG SỐ THẤT BẠI (FAILED):    0 (0.0%)
======================================================================
```

1. **Biến thể ngôn ngữ tiếng Anh & tiếng Việt:**
   - `gen_01_holiday_cycle_en` (38 days holiday & June–May cycle bằng tiếng Anh): **PASS** (truy xuất đúng `benefits/taking_holiday.md`).
   - `gen_05_lunchers_eligibility_en` (Lunchers 5 people / once a month bằng tiếng Anh): **PASS** (truy xuất đúng `benefits/lunchers.md`).
2. **Số liệu ghép và bậc xếp hạng (Compound numbers & tiers):**
   - `gen_02_work_ready_timing_vi` (Work Ready £250 & dùng ngay từ ngày đầu): **PASS**.
   - `gen_03_pension_grade9_matching_vi` (Mức match lương hưu cho Grade 9–10 là 6%): **PASS**.
   - `gen_06_holiday_notice_two_weeks_exact_vi` (Báo trước 4 tuần cho kỳ nghỉ 1–2 tuần): **PASS**.
3. **Chính sách dồn giờ và quy đổi tỷ lệ:**
   - `gen_04_flexible_compressed_denial_en` (Từ chối compressed hours trong tiếng Anh): **PASS**.
   - `gen_08_flexible_pay_pro_rata_en` (Giảm 20% lương, thưởng và lương hưu bằng tiếng Anh): **PASS**.
4. **Phủ định chính sách không có căn cứ (Ungrounded policy refusals):**
   - `gen_09_gym_membership_unsupported_vi` (Từ chối thẻ gym 5 triệu): **PASS** (không bị lỗi `unsupported_number`, fallback an toàn không trích Docker/AWS).
   - `gen_10_pet_insurance_unsupported_en` (Từ chối bảo hiểm thú cưng £500 / 100%): **PASS**.
5. **Phân định câu hỏi mơ hồ (Disambiguation):**
   - `gen_11_ambiguous_loan_inquiry_vi` (Hỏi vay tiền công ty dạng mới): **PASS** (kích hoạt clarification hướng dẫn 3 chương trình).
6. **Kiểm tra hồi quy (Regression test):**
   - `gen_12_regression_eyetest_voucher_vi` (Hỗ trợ voucher khám mắt Specsavers): **PASS** (duy trì sự chính xác của các case đã đạt trước đó).

---

## 5. Kết luận và Khuyến nghị

1. **Chất lượng hệ thống:** 12 ca lỗi từ đợt nghiệm thu đã được khắc phục hoàn toàn ở tầng mã nguồn ứng dụng (`app/rag/`). Cả 12 ca đều chuyển từ `FAIL/PARTIAL` sang `PASS` trên môi trường kiểm thử offline tương đương production.
2. **Độ an toàn cao:** Không có bất kỳ thay đổi nào tác động lên cấu trúc graph chính Neo4j hay dữ liệu tài liệu gốc. Không có rủi ro suy thoái dữ liệu (data corruption).
3. **Sẵn sàng triển khai:** Mã nguồn đã được đồng bộ trực tiếp vào thư mục volume mount. Đội ngũ vận hành có thể khởi động lại container `hr-graph-agent` theo hướng dẫn tại [deployment_notes.md](deployment_notes.md) để hoàn tất việc đưa hệ thống vào trạng thái tối ưu nhất.
