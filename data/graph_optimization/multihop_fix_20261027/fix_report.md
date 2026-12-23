# Báo Cáo Sửa Lỗi Triển Khai Multi-Hop Retrieval (Vòng Sửa Phạm Vi Cố Định)

**Thời gian hoàn thành:** 2026-10-27  
**Phạm vi:** Sửa lỗi theo báo cáo Codex Review (`multihop_codex_review_20261027`) — vòng sửa phạm vi cố định (fixed-scope bugfix cycle), không thiết kế mới.  
**Thư mục Artifacts:** `data/graph_optimization/multihop_fix_20261027/`

---

## 1. Tóm Tắt Kết Quả Đóng Lỗi

| Mã | Hạng mục | Trạng thái | File sửa chính | Test hồi quy chứng minh |
| :--- | :--- | :--- | :--- | :--- |
| **F1** | Requirement Coverage & Dependency Validation | **FIXED** | [multihop.py](file:///c:/Users/Admin/OneDrive/Documents/AIE(KS)/hr-onboarding-agent/app/rag/multihop.py), [retrieval_plan.py](file:///c:/Users/Admin/OneDrive/Documents/AIE(KS)/hr-onboarding-agent/app/rag/retrieval_plan.py) | `test_f1_a`, `test_f1_b`, `test_f1_c`, `test_f1_d`, `test_f1_e` (5/5 PASS) |
| **F2** | Context Budget & Fair Allocation | **FIXED** | [evidence_selection.py](file:///c:/Users/Admin/OneDrive/Documents/AIE(KS)/hr-onboarding-agent/app/rag/evidence_selection.py) | `test_f2_a`, `test_f2_b`, `test_f2_c`, `test_f2_d`, `test_f2_e` (5/5 PASS) |
| **F3** | Gold Benchmark Dataset Standardization | **FIXED** | [benchmark_cases_v2.json](file:///c:/Users/Admin/OneDrive/Documents/AIE(KS)/hr-onboarding-agent/data/graph_optimization/multihop_fix_20261027/benchmark_cases_v2.json), [validate_gold_benchmark.py](file:///c:/Users/Admin/OneDrive/Documents/AIE(KS)/hr-onboarding-agent/scripts/validate_gold_benchmark.py) | `validate_gold_benchmark.py` (30/30 cases PASS) |
| **F4** | Grader Metrics & False-Positive Prevention | **FIXED** | [evaluate_multihop_benchmark.py](file:///c:/Users/Admin/OneDrive/Documents/AIE(KS)/hr-onboarding-agent/scripts/evaluate_multihop_benchmark.py) | `test_f4_a`, `test_f4_b`, `test_f4_c`, `test_f4_d`, `test_f4_e`, `test_f4_f` (6/6 PASS) |
| **F5/F6** | Request-Global Budget, Monotonic Deadline, Snapshot Integrity | **FIXED** | [multihop.py](file:///c:/Users/Admin/OneDrive/Documents/AIE(KS)/hr-onboarding-agent/app/rag/multihop.py), [service.py](file:///c:/Users/Admin/OneDrive/Documents/AIE(KS)/hr-onboarding-agent/app/rag/service.py) | `test_f5_a`, `test_f5_b`, `test_f6_d` (3/3 PASS) |
| **F7** | Preservation of Single Query Legacy Path | **FIXED** | [service.py](file:///c:/Users/Admin/OneDrive/Documents/AIE(KS)/hr-onboarding-agent/app/rag/service.py) | `test_f7_a` (1/1 PASS) |
| **Phụ** | Frontend Contract & Ops Clarifications | **FIXED** | [citation_registry.py](file:///c:/Users/Admin/OneDrive/Documents/AIE(KS)/hr-onboarding-agent/app/rag/citation_registry.py) | Unit tests in `test_multihop_unit.py` |

---

## 2. Đóng Băng Baseline & Bằng Chứng Red/Green

### 2.1. Đóng băng mã nguồn ban đầu
Toàn bộ hash SHA-256 ban đầu được ghi lại trong [file_hashes.json](file:///c:/Users/Admin/OneDrive/Documents/AIE(KS)/hr-onboarding-agent/data/graph_optimization/multihop_fix_20261027/file_hashes.json).

### 2.2. Kiểm thử Red (trước khi sửa code)
Tất cả 5 lỗi nghiệp vụ từ Codex review được chuyển hóa thành regression test suite có assertion rõ ràng tại [test_multihop_codex_fixes.py](file:///c:/Users/Admin/OneDrive/Documents/AIE(KS)/hr-onboarding-agent/tests/test_multihop_codex_fixes.py).
Khi chạy trên mã nguồn ban đầu:
- **Kết quả:** 10 FAILURES, 1 ERROR, 6 PASSED.
- **Log thực thi RED:** [test_red_output.log](file:///c:/Users/Admin/OneDrive/Documents/AIE(KS)/hr-onboarding-agent/data/graph_optimization/multihop_fix_20261027/test_red_output.log).
  - Tái hiện chính xác Probe 1: budget 1000 nhưng tạo 2.271 ký tự (`AssertionError: 2271 not less than or equal to 1000`).
  - Tái hiện chính xác Probe 2: retry do generation đổi gọi 8 search calls thay vì 4 (`AssertionError: 8 not less than or equal to 4`).
  - Tái hiện chính xác Probe 3: fact về probation condition khiến approval requirement bị đánh dấu `found` (`AssertionError: 'found' == 'unverified'`).
  - Tái hiện chính xác Probe 4: citation [999] với rỗng sources vẫn được nhận hợp lệ (`AssertionError: True is not false`).

### 2.3. Kiểm thử Green (sau khi sửa code)
- **Suite hồi quy Codex:** 20/20 PASSED (0 failures, 0 errors) trong 0.044s.
- **Log thực thi GREEN:** [test_green_output.log](file:///c:/Users/Admin/OneDrive/Documents/AIE(KS)/hr-onboarding-agent/data/graph_optimization/multihop_fix_20261027/test_green_output.log).
- **Unit suite hiện có:** 17/17 PASSED tại [test_multihop_unit.py](file:///c:/Users/Admin/OneDrive/Documents/AIE(KS)/hr-onboarding-agent/tests/test_multihop_unit.py).
- **Toàn bộ test suite dự án:** 183 tests (137 PASSED, 46 SKIPPED do yêu cầu live Neo4j, **0 FAILED, 0 ERRORS**).

---

## 3. Chi Tiết Các Sửa Đổi Kỹ Thuật

### 3.1. F1 — Requirement Coverage & Dependency Validation
- **Vấn đề cũ:** Coordinator coi bất kỳ fact nào trả về là yêu cầu đã được trả lời (`covered=True`). Do đó, fact chỉ nói về điều kiện thử việc ("Season ticket loan requires completed probation") khiến yêu cầu "ai phê duyệt khoản vay?" được gán `found` ngay từ Round 1, triệt tiêu cơ hội mở rộng Round 2. Đồng thời, người duyệt thử việc bị suy diễn chéo thành người duyệt khoản vay, và phân biệt hoa/thường (R1 != r1) làm đứt gãy clue propagation.
- **Cách sửa:**
  1. Thêm hàm `verify_fact_supports_requirement` trong [multihop.py](file:///c:/Users/Admin/OneDrive/Documents/AIE(KS)/hr-onboarding-agent/app/rag/multihop.py): kiểm tra quan hệ thẩm quyền (`APPROVED_BY`, `MANAGED_BY`, `HEAD_OF`, keyword: approve, sign-off, authority) và kiểm tra tương thích chủ đề (thẩm quyền probation không thỏa mãn yêu cầu phê duyệt khoản vay).
  2. Phân loại trạng thái requirement rõ ràng: `found`, `unverified`, `missing`, `negative`, `blocked_missing_dependency`.
  3. Kích hoạt Round 2 expansion cho các requirement ở trạng thái `unverified`.
  4. Chuẩn hóa ID requirement và dependency bằng `.casefold()`, giải quyết triệt để lỗi phân biệt R1 / r1.
  5. Chỉ truyền target_node làm clue mở rộng khi target_node là thực thể cụ thể và fact đã được xác minh (không truyền thực thể chung như "Employee").
  6. Sau khi cắt gọt budget, tính toán lại coverage dựa trên các facts thực sự còn lại trong final context.

### 3.2. F2 — Context Budget & Fair Allocation
- **Vấn đề cũ:** Hàm `build_multihop_context` chỉ đo độ dài của trường `f.chunk_context` thô, bỏ qua metadata, qualifiers, citation header, surrounding context và block separators. Chunk đầu tiên vượt cap vẫn được nhận nguyên khối. Khi vượt cap thì cắt ngang văn bản làm đứt gãy điều kiện hoặc ngoại lệ.
- **Cách sửa:**
  1. Thêm hàm `render_chunk_block`: đo lường độ dài thực tế của toàn bộ block hiển thị (tiêu đề tài liệu, phiên bản, review status, qualifiers, nguyên văn evidence, context xung quanh và dòng phân cách).
  2. Thêm hàm `compact_context_sentence`: khi block quá dài, trích xuất câu nguyên vẹn bao quanh evidence, không bao giờ cắt cụt giữa mệnh đề điều kiện.
  3. Cơ chế phân bổ công bằng hai lượt (Two-pass allocation): Pass 1 cấp quota đều cho mỗi requirement (`max_chars // len(requirements)`), Pass 2 phân bổ dung lượng dư cho các requirement còn candidate.
  4. Vòng lặp kiểm soát giới hạn cứng (`while len(final_context) > max_chars`): kiên quyết loại bỏ block thừa nếu không thể vừa ngân sách, bảo đảm `len(final_context) <= max_chars` trong 100% trường hợp.
  5. Citations chỉ được đánh số sequential `[1]..[N]` sau khi đã chốt toàn bộ facts cuối cùng trong context.

### 3.3. F5 & F6 — Request-Global Search Budget, Monotonic Deadline & Snapshot Consistency
- **Vấn đề cũ:** `MultiHopCoordinator` coi search budget (4 lượt) và deadline là của riêng từng instance. Khi generation thay đổi, coordinator mới được khởi tạo lại và được cấp mới 4 lượt search (dẫn đến 8 lượt gọi thực tế), trong khi trace chỉ báo 4. Lỗi đọc `Neo4jStore.state()` bị nuốt và trả `{}` dẫn đến retrieval với generation null.
- **Cách sửa:**
  1. Cấu trúc lại `MultiHopCoordinator`: nhận `initial_search_calls`, `initial_queries_executed`, và `deadline` (tính bằng `time.monotonic()`).
  2. Retry do generation đổi kế thừa số lượt search đã dùng: tổng số lượt gọi search trên toàn bộ request luôn $\le \text{max\_search\_calls}$ (chính xác $\le 4$).
  3. Trace tổng hợp toàn bộ các truy vấn và số lượt search thực tế đã gọi qua mọi attempt.
  4. Deadline monotonic không bị làm mới khi retry.
  5. Bắt lỗi đọc GraphState ngay từ đầu: nếu GraphState lỗi hoặc không sẵn sàng, trả về cấu trúc lỗi có kiểm soát (`intent: 'service_unavailable'`, `stop_reason: 'state_unavailable'`).
  6. Nếu generation đổi lần 2 liên tiếp, trả về phản hồi có cấu trúc (`intent: 'service_unavailable'`, `stop_reason: 'generation_changed_twice'`), ngăn chặn lặp vô hạn.

### 3.4. F7 — Giữ Nguyên Tuyến Đường Di Sản (Legacy Path) Cho Câu Đơn
- **Vấn đề cũ:** Khi bật `multihop_enabled=True`, mọi câu hỏi đều bị ép qua planner và multi-hop coordinator, khiến limit bị giảm từ 15 xuống 8 và bỏ qua bước `adjacent_facts` cần thiết cho câu đơn.
- **Cách sửa:**
  1. Tách helper dùng chung `_legacy_graph_answer` trong [service.py](file:///c:/Users/Admin/OneDrive/Documents/AIE(KS)/hr-onboarding-agent/app/rag/service.py).
  2. Khi `multihop_enabled=True`:
     - Nếu `not is_compound_question(question)`: chuyển ngay sang `_legacy_graph_answer`, giữ nguyên limit=15 và gọi `adjacent_facts`.
     - Nếu planner trả về kế hoạch `direct` (chỉ 1 requirement): chuyển tiếp sang `_legacy_graph_answer`, không chạy coordinator đa bước vô ích.

### 3.5. F3 — Chuẩn Hóa Toàn Diện Bộ Gold Benchmark v2
- **Vấn đề cũ:** Cả 30 benchmark case đều trỏ vào file tài liệu không tồn tại trên đĩa (`benefits/annual_leave.md`, `company/probation.md`, `benefits/cyclescheme.md`, v.v.). Các con số kỳ vọng bị sai lệch nghiêm trọng (Work Ready £200 thay vì £250; Season Ticket Loan £2500 thay vì tối đa 1 tháng lương net; Cycle to Work không rõ hạn mức thay vì £2500; Phép năm 25+8 ngày thay vì 38 ngày inclusive of bank holidays; Mua thêm phép bị gán quy trình 12 tháng dù không có trong handbook).
- **Cách sửa:**
  1. Tạo bộ chuẩn mới [benchmark_cases_v2.json](file:///c:/Users/Admin/OneDrive/Documents/AIE(KS)/hr-onboarding-agent/data/graph_optimization/multihop_fix_20261027/benchmark_cases_v2.json) độc lập, giữ nguyên bộ cũ làm bằng chứng.
  2. 100% 30 case được đối chiếu với tài liệu thực tế tại `data/documents/`:
     - `bench_01`, `14`, `19`, `23`, `29`: 38 ngày phép năm (từ tháng 6 đến tháng 5), inclusive of public and bank holidays, pro-rata cho bán thời gian.
     - `bench_06`, `11`, `25`: Work Ready allowance là £250 từ ngày đầu tiên; điều kiện tiên quyết bắt buộc là hoàn thành DSE qua iHASCO.
     - `bench_08`, `09`, `24`: CycleScheme có hạn mức tối đa là £2.500; trả góp salary sacrifice 12 tháng; People team duyệt.
     - `bench_09`, `17`, `27`: Season Ticket Loan có hạn mức tối đa một tháng lương thực nhận (one month's net salary); chỉ dành cho nhân viên đã hoàn tất thử việc; handbook không giao quyền duyệt khoản vay cho Line Manager.
     - `bench_03`: Tiêu chuẩn 40 giờ từ thứ Hai đến thứ Sáu (Monday to Friday, 40 hours) cho mọi vị trí (theo `benefits/flexible_working.md`).
     - `bench_22`: Chính sách mua thêm phép (buying holiday) không có trong handbook $\rightarrow$ cập nhật `expected_behavior: 'abstain'`, ghi rõ lý do.
  3. Ghi nhận mã băm SHA-256 của từng file nguồn vào trường `source_hashes`.
  4. Trích xuất nguyên văn `evidence_passages` (chính xác từng ký tự trong file đĩa) cho từng claim.
  5. Xây dựng script kiểm tra [validate_gold_benchmark.py](file:///c:/Users/Admin/OneDrive/Documents/AIE(KS)/hr-onboarding-agent/scripts/validate_gold_benchmark.py) tích hợp chặn chạy benchmark nếu gold không hợp lệ.

### 3.6. F4 — Sửa Grader & Khôi Phục Tính Trung Thực Của Chỉ Số
- **Vấn đề cũ:** Grader coi khớp 3 token đầu là đúng claim; câu phủ định ("công ty không cung cấp 25 ngày phép") vẫn được tính điểm; citation giả [999] không có sources vẫn pass; nhóm partial chưa chạy vẫn ghi 100% accuracy; so sánh paired comparison chia sai mẫu số.
- **Cách sửa:**
  1. Bỏ quy tắc 3 token đầu. Yêu cầu độ phủ $\ge 70\%$ substantive tokens + đối chiếu số liệu bắt buộc.
  2. Thêm bộ phát hiện mâu thuẫn điều kiện (ví dụ `including` vs `excluding`, `bao gom` vs `khong bao gom`) và phát hiện câu phủ định (`does not provide`, `cannot provide`, `khong cung cap`, `khong co`).
  3. Kiểm tra citation đối chiếu với `sources` thực tế trả về: [999] với rỗng sources bị đánh dấu `valid_citations = False`.
  4. Thêm hàm `check_citation_supports_claim`: phân biệt rõ nguồn có tồn tại trong danh sách với việc nguồn đó có thực sự chứa nội dung chứng minh cho claim hay không.
  5. Đánh giá riêng biệt từng nhóm hành vi (`answer`, `partial`, `abstain`, `clarify`). Nếu nhóm nào chưa có case chạy trong benchmark, ghi nhận minh bạch là `"not_evaluated"`, tuyệt đối không giả định 100%.
  6. Hàm `compare_paired_benchmarks` chỉ so sánh trên giao của các case IDs hoàn thành thành công ở cả 2 phiên bản (common intersection).

### 3.7. Sửa Đổi Phụ
- **Frontend Contract:** Cập nhật `CitationRegistry.to_sources()` bổ sung `title: f.fact`, `file_type: "graph"`, `chunk_index` để bảo đảm thuộc tính `source.title` của frontend không bao giờ bị `undefined`.
- **Tài liệu Ops:** Làm rõ thao tác cập nhật cấu hình: `docker compose restart` không nạp lại thay đổi trong `env_file`. Phải sử dụng `docker compose up -d --force-recreate` khi áp dụng biến môi trường mới (không thực thi restart trong vòng sửa này theo ràng buộc).

---

## 4. Bảng Đối Chiếu 30 Benchmark Cases (v1 vs v2)

Tóm tắt từ [gold_audit.json](file:///c:/Users/Admin/OneDrive/Documents/AIE(KS)/hr-onboarding-agent/data/graph_optimization/multihop_fix_20261027/gold_audit.json):

| Case ID | Nhóm | File v1 (Không tồn tại) | File v2 (Thực tế) | Điều chỉnh chính |
| :--- | :--- | :--- | :--- | :--- |
| `bench_01` | simple_regression | benefits/annual_leave.md | benefits/taking_holiday.md | 25 ngày $\rightarrow$ 38 ngày inclusive of bank holidays |
| `bench_02` | simple_regression | company/probation.md | guides/line-management/probation.md | Trích xuất nguyên văn notice 1 tuần trong thử việc |
| `bench_03` | simple_regression | guides/working_hours.md | benefits/flexible_working.md | Bỏ giả định 37.5h $\rightarrow$ 40h Monday-Friday theo handbook |
| `bench_04` | simple_regression | benefits/sick_leave.md | guides/welfare/sick_leave.md | Bỏ 10am $\rightarrow$ báo team 'by start of business' |
| `bench_05` | simple_regression | guides/security.md | guides/office/clear_desk_clear_screen.md | Trích xuất lock screen và clear confidential info |
| `bench_06` | simple_regression | benefits/work_ready_allowance.md | benefits/work_ready.md | £200 $\rightarrow$ £250 và bổ sung điều kiện bắt buộc DSE qua iHASCO |
| `bench_07` | simple_regression | benefits/pension.md | benefits/pension_scheme.md | 5% $\rightarrow$ 4% tối thiểu matching qua Scottish Widows |
| `bench_08` | simple_regression | benefits/cyclescheme.md | benefits/cycle_to_work_scheme.md | Hạn mức không rõ $\rightarrow$ chính xác £2.500 |
| `bench_09` | multi_intent_independent | season_ticket.md, cyclescheme.md | season_ticket_loan.md, cycle_to_work_scheme.md | Vé mùa £2500 $\rightarrow$ 1 tháng lương net; xe đạp £2500 |
| `bench_10` | multi_intent_independent | benefits/pension.md | benefits/pension_scheme.md | Cố định 5%/3% $\rightarrow$ matching theo grade (4% đến 9%) |
| `bench_11` | multi_intent_independent | work_ready_allowance.md, learning.md | work_ready.md, guides/learning/README.md | Work ready £250; học tập phân tầng (tapered) theo role level |
| `bench_12` | multi_intent_independent | probation.md, notice_periods.md | guides/line-management/probation.md | 1 tuần trong thử việc; sau thử việc hiển thị trong HiBob |
| `bench_13` | multi_intent_independent | lost_laptop.md, passwords.md | guides/security/lost_or_stolen.md, password_policy.md | Báo Police (crime number), #ops-it-support, Compliance; 1Password MFA |
| `bench_14` | multi_intent_independent | benefits/annual_leave.md | benefits/taking_holiday.md | 38 ngày inclusive of bank holidays; không có carryover |
| `bench_15` | multi_intent_independent | benefits/expenses.md | guides/compensation/expenses.md | Nộp qua Xero trong 90 ngày; client entertainment thỏa thuận trước |
| `bench_16` | multi_intent_independent | maternity.md, paternity.md | guides/welfare/parental_leave.md | Maternity 16 tuần full pay (max 52 tuần); Paternity 10 tuần full pay |
| `bench_17` | multi_hop_dependency | probation.md, season_ticket.md | season_ticket_loan.md, guides/line-management/probation.md | Không vay khi thử việc; max 1 tháng lương net; Line Manager không duyệt vay |
| `bench_18` | multi_hop_dependency | techscheme.md, exit.md | benefits/help_to_buy_tech.md | Nợ còn lại trừ vào kỳ lương thực nhận cuối cùng (final net pay) |
| `bench_19` | multi_hop_dependency | annual_leave.md, working_hours.md | benefits/taking_holiday.md, flexible_working.md | Pro-rata trên cơ sở chuẩn 38 ngày và tuần 5 ngày |
| `bench_20` | multi_hop_dependency | flexible_working.md, probation.md | benefits/flexible_working.md | Báo trước lý tưởng từ 2 tháng trở lên cho formal request |
| `bench_21` | multi_hop_dependency | sick_leave.md, probation.md | guides/line-management/probation.md | Line Manager đề xuất, 'Head of' quyết định gia hạn thử việc |
| `bench_22` | multi_hop_dependency | buying_holiday.md, annual_leave.md | benefits/taking_holiday.md | Không có buying holiday $\rightarrow$ chuyển thành `abstain` |
| `bench_23` | partial_missing_evidence | benefits/annual_leave.md | benefits/taking_holiday.md | 38 ngày phép tại Anh; thiếu BHXH Việt Nam |
| `bench_24` | partial_missing_evidence | benefits/cyclescheme.md | benefits/cycle_to_work_scheme.md | CycleScheme £2500; thiếu thông tin thẻ tập gym |
| `bench_25` | partial_missing_evidence | benefits/work_ready_allowance.md | benefits/work_ready.md | Work Ready £250 (DSE); thiếu thông tin trợ cấp thuê nhà |
| `bench_26` | partial_missing_evidence | benefits/maternity.md | guides/welfare/parental_leave.md | Thai sản 16 tuần full pay; thiếu childcare voucher |
| `bench_27` | negative_conflict_distractor | probation.md, season_ticket.md | season_ticket_loan.md, probation.md | Line Manager không duyệt giải ngân vé mùa; chỉ People/PAYE |
| `bench_28` | negative_conflict_distractor | security.md, code_of_conduct.md | guides/security/acceptable_use_policy.md | Laptop cấp cho mục đích công việc; chỉ dùng cá nhân hợp lý |
| `bench_29` | negative_conflict_distractor | benefits/annual_leave.md | benefits/taking_holiday.md | Bác bỏ phép cộng dồn 61 ngày; chính sách là 38 ngày inclusive |
| `bench_30` | negative_conflict_distractor | techscheme.md, pension.md | hiring_contractors.md, pension_scheme.md, help_to_buy_tech.md | Contractor là off-payroll nên không tham gia scheme qua payroll |

---

## 5. Xác Nhận Ràng Buộc & Hạn Chế Còn Lại

1. **Ràng buộc tuân thủ 100%:**
   - Không sửa, không reset, không publish hay thay đổi schema trên Neo4j.
   - Không sửa đổi bất kỳ nội dung nào trong `data/documents/`.
   - Giữ nguyên `MULTIHOP_ENABLED=false` mặc định trong cấu hình; không restart hoặc deploy production container.
   - **Tuyệt đối không gọi live LLM** trong vòng sửa lỗi này (toàn bộ kiểm thử thực hiện qua unit test, mock, và parser deterministic).
   - Toàn bộ báo cáo và probe cũ được giữ nguyên làm bằng chứng lịch sử.

2. **Hạn chế còn lại:**
   - Việc xác minh ngữ nghĩa sâu giữa câu hỏi và bằng chứng hiện dựa trên taxonomy và quan hệ có cấu trúc; chưa có bước LLM-in-the-loop để suy luận tự do (sẽ được đánh giá trong đợt live benchmark tiếp theo).
   - Deadline tầng ứng dụng là soft deadline giữa các round điều phối; hard deadline phụ thuộc vào transaction timeout của Neo4j driver.

---

## 6. Danh Mục Artifacts Tạo Mới

Toàn bộ artifacts được lưu tại `data/graph_optimization/multihop_fix_20261027/`:
- `fix_report.md`: Báo cáo chi tiết này.
- `issue_closure.json`: Báo cáo đóng lỗi có cấu trúc cho từng hạng mục F1–F7.
- `test_results.json`: Kết quả chi tiết của test hồi quy, unit test và full test suite.
- `gold_audit.json`: Nhật ký kiểm toán 30 benchmark cases.
- `benchmark_cases_v2.json`: Bộ 30 benchmark cases chuẩn hóa v2 kèm SHA-256 và verbatim passages.
- `file_hashes.json`: Bảng hash SHA-256 đối chiếu baseline và post-fix.
- `test_red_output.log`: Bằng chứng thực thi RED (10 failures, 1 error trên unpatched code).
- `test_green_output.log`: Bằng chứng thực thi GREEN (20/20 passes trên patched code).
