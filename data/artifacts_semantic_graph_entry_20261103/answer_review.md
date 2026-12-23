# Live A/B Answer Evaluation Report

This evaluation compares end-to-end answers produced by **Strategy A (Lexical Graph Baseline)** vs **Strategy C (Semantic Sidecar Graph Entry)** across 15 representative cases.

## Summary Overview

| Case ID | Category | Strategy A Quality | Strategy C Quality | Verdict |
|---|---|---|---|---|
| `vi_01` | vietnamese_paraphrase | Answered | Abstains/Generic | Review Needed |
| `vi_02` | vietnamese_paraphrase | Answered | Answered | Both Answered |
| `vi_05` | vietnamese_paraphrase | Answered | Answered | Both Answered |
| `vi_06` | vietnamese_paraphrase | Answered | Answered | Both Answered |
| `vi_08` | vietnamese_paraphrase | Answered | Answered | Both Answered |
| `en_01` | english_paraphrase | Answered | Answered | Both Answered |
| `en_02` | english_paraphrase | Answered | Answered | Both Answered |
| `en_05` | english_paraphrase | Answered | Answered | Both Answered |
| `en_08` | english_paraphrase | Answered | Answered | Both Answered |
| `multi_01` | multi_intent | Answered | Answered | Both Answered |
| `multi_03` | multi_intent | Answered | Answered | Both Answered |
| `multi_05` | multi_intent | Answered | Answered | Both Answered |
| `ood_01` | out_of_domain | Answered | Answered | Check |
| `ood_02` | out_of_domain | Answered | Answered | Check |
| `trap_01` | trap | Answered | Answered | Both Answered |

---

## Detailed Case-by-Case Analysis

### Case 1: `vi_01` (vietnamese_paraphrase)

**Question**: Tôi muốn hỏi mỗi năm công ty cấp cho nhân viên bao nhiêu ngày nghỉ có hưởng lương?

**Expected Documents**: `['benefits/taking_holiday.md']`
**Expected Evidence**: `['38 days', 'leave available']`

#### Strategy A (Lexical Baseline)
- **Latency**: 6505.5 ms
- **Citations**: []
- **Answer**:
> Theo handbook Made Tech tại Anh, tất cả thành viên trong nhóm có sẵn 38 ngày nghỉ (bao gồm các ngày lễ chính thức và ngày nghỉ ngân hàng, áp dụng tính theo tỷ lệ thời gian làm việc cho nhân viên bán thời gian) trong khoảng thời gian từ tháng 6 đến tháng Năm [1].

#### Strategy C (Semantic Sidecar Entry)
- **Latency**: 2503.49 ms
- **Citations**: []
- **Answer**:
> Theo handbook Made Tech tại Anh, các nguồn tài liệu nội bộ đưa ra thông tin khác nhau về số ngày nghỉ phép năm có hưởng lương: tài liệu về chính sách nghỉ phép ghi nhận tất cả thành viên có **38 ngày** nghỉ khả dụng từ tháng 6 đến tháng 5 (đã bao gồm ngày lễ, Tết và tính theo tỷ lệ thời gian làm việc đối với nhân viên bán thời gian) [1], trong khi tài liệu giới thiệu phúc lợi chung tại README nêu mức **30 ngày** nghỉ phép năm có hưởng lương [6]. Do các nguồn đưa ra con số khác nhau mà không có thông tin chi tiết về phạm vi áp dụng chi tiết của từng mức, bạn nên liên hệ bộ phận HR để được xác nhận chính xác con số áp dụng cho trường hợp của mình [1], [6].

---

### Case 2: `vi_02` (vietnamese_paraphrase)

**Question**: Khoản vay vé tàu đi lại hàng năm có mức trần tối đa là bao nhiêu tiền?

**Expected Documents**: `['benefits/season_ticket_loan.md']`
**Expected Evidence**: `["one month's net salary", 'season ticket']`

#### Strategy A (Lexical Baseline)
- **Latency**: 0.44 ms
- **Citations**: []
- **Answer**:
> Công ty hiện không có chương trình cho vay tiền mặt tự do. Tuy nhiên, Made Tech có các chương trình hỗ trợ tài chính và trả góp phục vụ mục đích cụ thể:
> - Season Ticket Loan: cho vay không lãi suất để mua vé đi lại (season ticket) hàng năm sau khi hoàn thành thử việc.
> - Cycle to Work: hỗ trợ mua xe đạp và phụ kiện đi làm qua khấu trừ lương.
> - TechScheme: hỗ trợ mua thiết bị công nghệ qua khấu trừ lương.
> Bạn vui lòng làm rõ nhu cầu hoặc mục đích cụ thể để được hướng dẫn chính xác.

#### Strategy C (Semantic Sidecar Entry)
- **Latency**: 0.5 ms
- **Citations**: []
- **Answer**:
> Công ty hiện không có chương trình cho vay tiền mặt tự do. Tuy nhiên, Made Tech có các chương trình hỗ trợ tài chính và trả góp phục vụ mục đích cụ thể:
> - Season Ticket Loan: cho vay không lãi suất để mua vé đi lại (season ticket) hàng năm sau khi hoàn thành thử việc.
> - Cycle to Work: hỗ trợ mua xe đạp và phụ kiện đi làm qua khấu trừ lương.
> - TechScheme: hỗ trợ mua thiết bị công nghệ qua khấu trừ lương.
> Bạn vui lòng làm rõ nhu cầu hoặc mục đích cụ thể để được hướng dẫn chính xác.

---

### Case 3: `vi_05` (vietnamese_paraphrase)

**Question**: Công ty có hỗ trợ kinh phí mua xe đạp để đi lại làm việc không và tiết kiệm được bao nhiêu?

**Expected Documents**: `['benefits/cycle_to_work_scheme.md']`
**Expected Evidence**: `['save up to 42%', 'salary sacrifice']`

#### Strategy A (Lexical Baseline)
- **Latency**: 1675.03 ms
- **Citations**: []
- **Answer**:
> Theo handbook Made Tech tại Anh, công ty có tham gia chương trình Cycle to Work thông qua CycleScheme với hạn mức tối đa là £2.500 để mua xe đạp và các phụ kiện cần thiết [1], [14], [15]. 
> 
> Về mức tiết kiệm, thông qua CycleScheme, bạn có thể tiết kiệm được từ 25% đến 39% nhờ chính sách thuế và bảo hiểm quốc gia [4], [6]. Chi phí này sẽ được khấu trừ hàng tháng qua bảng lương của bạn trong thời hạn 12 tháng [2], [7]. Ví dụ, một chiếc xe đạp trị giá £1.000 có thể có giá từ £56.60 mỗi tháng trong 12 tháng [10], [11].

#### Strategy C (Semantic Sidecar Entry)
- **Latency**: 2085.41 ms
- **Citations**: []
- **Answer**:
> Theo handbook Made Tech tại Anh, công ty có tham gia chương trình Cycle to Work thông qua CycleScheme với giới hạn mức chi phí là £2500 để mua xe đạp và các phụ kiện cần thiết [3], [14], [15]. Về mức tiết kiệm, chương trình áp dụng hình thức "salary sacrifice" giúp bạn tiết kiệm được từ 25% đến 39% tiền thuế và bảo hiểm quốc gia trên tổng chi phí mua xe và phụ kiện [10], [12]. Chi phí này sẽ được trừ trực tiếp hàng tháng qua bảng lương của bạn trong thời hạn 12 tháng [8], [11].

---

### Case 4: `vi_06` (vietnamese_paraphrase)

**Question**: Quy định khung giờ làm việc cốt lõi của công ty bắt đầu và kết thúc lúc mấy giờ?

**Expected Documents**: `['benefits/flexible_working.md']`
**Expected Evidence**: `['10:00', '16:00', 'core hours']`

#### Strategy A (Lexical Baseline)
- **Latency**: 2129.67 ms
- **Citations**: []
- **Answer**:
> Theo handbook Made Tech tại Anh [1], tài liệu hiện tại không đề cập cụ thể về khung giờ làm việc cốt lõi bắt đầu và kết thúc lúc mấy giờ mà chỉ nêu chung rằng nhân viên làm việc từ Thứ Hai đến Thứ Sáu (40 giờ) và tự quản lý ngày làm việc của mình để đảm bảo hoàn thành cam kết [1]. Mình chưa thấy thông tin chi tiết này trong tài liệu HR hiện có, bạn vui lòng liên hệ trực tiếp với bộ phận HR để được giải đáp thêm nhé.

#### Strategy C (Semantic Sidecar Entry)
- **Latency**: 1689.16 ms
- **Citations**: []
- **Answer**:
> Theo handbook Made Tech tại Anh, tài liệu hiện có cho biết thông tin chung là nhân viên làm việc từ thứ Hai đến thứ Sáu (40 giờ) và công ty tin tưởng để bạn tự quản lý ngày làm việc của mình [3]. Tuy nhiên, mình chưa thấy thông tin cụ thể về khung giờ làm việc cốt lõi bắt đầu và kết thúc lúc mấy giờ trong tài liệu HR hiện có. Bạn vui lòng liên hệ trực tiếp với bộ phận HR để được giải đáp chi tiết nhé.

---

### Case 5: `vi_08` (vietnamese_paraphrase)

**Question**: Bảo hiểm nhân thọ và mất sức lao động chi trả quyền lợi tử tuất gấp mấy lần lương cơ bản?

**Expected Documents**: `['benefits/income_protection_and_life_insurance.md']`
**Expected Evidence**: `['4 times', 'base salary']`

#### Strategy A (Lexical Baseline)
- **Latency**: 2012.12 ms
- **Citations**: []
- **Answer**:
> Theo handbook lịch sử Made Tech tại Anh, bảo hiểm nhân thọ chi trả quyền lợi tử tuất bằng 4 lần mức lương hàng năm của bạn [1]. Trong khi đó, chính sách bảo hiểm thu nhập áp dụng khi không thể làm việc do ốm đau hoặc khuyết tật nghiêm trọng sẽ chi trả 75% tiền lương trong thời gian tối đa 2 năm [7]. Nếu bạn có thêm thắc mắc nào khác, vui lòng liên hệ bộ phận HR để được hỗ trợ chi tiết.

#### Strategy C (Semantic Sidecar Entry)
- **Latency**: 1452.28 ms
- **Citations**: []
- **Answer**:
> Theo handbook Made Tech tại Anh, chính sách bảo hiểm nhân thọ chi trả quyền lợi tử tuất bằng 4 lần mức lương hằng năm của bạn [1].

---

### Case 6: `en_01` (english_paraphrase)

**Question**: How many days off am I entitled to take each annual cycle?

**Expected Documents**: `['benefits/taking_holiday.md']`
**Expected Evidence**: `['38 days', 'leave']`

#### Strategy A (Lexical Baseline)
- **Latency**: 1214.67 ms
- **Citations**: []
- **Answer**:
> Theo handbook Made Tech tại Anh, mình chưa thấy thông tin cụ thể về số ngày nghỉ phép năm mà bạn được hưởng trong tài liệu HR hiện có. Các tài liệu hiện tại chỉ đề cập đến ngân sách học tập cá nhân hằng năm [1] và thời gian nghỉ không lương (unbilled leave) dành cho nhà thầu giữa các dự án [5]. Bạn vui lòng liên hệ bộ phận HR để được giải đáp chính xác về số ngày nghỉ phép nhé.

#### Strategy C (Semantic Sidecar Entry)
- **Latency**: 2124.69 ms
- **Citations**: []
- **Answer**:
> Theo handbook Made Tech tại Anh, tất cả thành viên có 38 ngày nghỉ phép mỗi năm trong khoảng thời gian từ tháng 6 đến tháng 5 năm sau, đã bao gồm các ngày lễ và nghỉ ngân hàng (tính theo tỷ lệ thời gian làm việc đối với nhân viên bán thời gian) [2].

---

### Case 7: `en_02` (english_paraphrase)

**Question**: What is the borrowing cap when requesting an advance for my commuter train pass?

**Expected Documents**: `['benefits/season_ticket_loan.md']`
**Expected Evidence**: `["one month's net salary", 'season ticket']`

#### Strategy A (Lexical Baseline)
- **Latency**: 1088.71 ms
- **Citations**: []
- **Answer**:
> Mình chưa thấy thông tin cụ thể về hạn mức vay (borrowing cap) khi ứng trước tiền mua vé tàu trong tài liệu HR hiện có tại Anh [5], [7]. Bạn vui lòng liên hệ trực tiếp với bộ phận HR để được hỗ trợ thêm nhé.

#### Strategy C (Semantic Sidecar Entry)
- **Latency**: 2396.41 ms
- **Citations**: []
- **Answer**:
> Theo handbook Made Tech tại Anh, mình chưa thấy thông tin cụ thể về hạn mức ứng trước (borrowing cap) khi yêu cầu ứng tiền mua vé tàu đi lại (commuter train pass) trong tài liệu HR hiện có. Bạn vui lòng liên hệ với bộ phận HR hoặc đội ngũ tài chính qua kênh `#ops-finance` để được giải đáp chi tiết nhé.

---

### Case 8: `en_05` (english_paraphrase)

**Question**: Can I obtain a bicycle for my daily journey to the office and how much tax do I save?

**Expected Documents**: `['benefits/cycle_to_work_scheme.md']`
**Expected Evidence**: `['save up to 42%', 'salary sacrifice']`

#### Strategy A (Lexical Baseline)
- **Latency**: 1238.1 ms
- **Citations**: []
- **Answer**:
> Mình chưa thấy thông tin về việc mua xe đạp hay mức tiết kiệm thuế trong tài liệu HR hiện có của handbook Made Tech tại Anh. Bạn vui lòng liên hệ bộ phận HR để được hỗ trợ thêm nhé.

#### Strategy C (Semantic Sidecar Entry)
- **Latency**: 2339.61 ms
- **Citations**: []
- **Answer**:
> Theo handbook Made Tech tại Anh, bạn hoàn toàn có thể nhận được xe đạp và phụ kiện thông qua chương trình Cycle to Work [10] với mức giá trị tối đa áp dụng là £2500 [14]. Thông qua hình thức trừ lương (salary sacrifice), chương trình giúp bạn tiết kiệm được từ 25% đến 39% tiền thuế và bảo hiểm quốc gia [1, 6]. Bạn cũng có thể sử dụng công cụ tính toán Savings Calculator trên trang web của CycleScheme để biết chính xác số tiền mình sẽ tiết kiệm được cho gói sản phẩm đã chọn [13].

---

### Case 9: `en_08` (english_paraphrase)

**Question**: How large is the financial payout to loved ones in the event of an employee death?

**Expected Documents**: `['benefits/income_protection_and_life_insurance.md']`
**Expected Evidence**: `['4 times', 'base salary']`

#### Strategy A (Lexical Baseline)
- **Latency**: 1233.17 ms
- **Citations**: []
- **Answer**:
> Theo handbook Made Tech tại Anh, mình chưa thấy thông tin cụ thể về mức hỗ trợ tài chính cho người thân trong trường hợp nhân viên qua đời. Tài liệu hiện chỉ đề cập đến chương trình hỗ trợ nhân viên (Employee Assistance Programme) cung cấp tư vấn về các vấn đề tài chính, pháp lý và gia đình [1]. Bạn vui lòng liên hệ bộ phận HR để được giải đáp chi tiết hơn nhé.

#### Strategy C (Semantic Sidecar Entry)
- **Latency**: 1568.63 ms
- **Citations**: []
- **Answer**:
> Theo handbook mô phỏng lịch sử của Made Tech tại Anh, công ty cung cấp bảo hiểm nhân thọ cho tất cả nhân viên nhằm hỗ trợ tài chính cho người thân của bạn trong trường hợp qua đời [1], [2]. Chính sách này chi trả số tiền bằng 4 lần mức lương hàng năm của bạn [3].

---

### Case 10: `multi_01` (multi_intent)

**Question**: Hạn mức vay vé mùa là bao nhiêu và thời gian trả góp qua lương là mấy tháng?

**Expected Documents**: `['benefits/season_ticket_loan.md']`
**Expected Evidence**: `["one month's net salary", '10 months']`

#### Strategy A (Lexical Baseline)
- **Latency**: 2372.49 ms
- **Citations**: []
- **Answer**:
> Hạn mức vay vé mùa tại Made Tech (Anh) là tối đa bằng giá trị **một tháng lương ròng** của nhân viên【1】.  
> Khoản vay sẽ được **trả góp tự động mỗi tháng** thông qua PAYE từ lương ròng của bạn【2】.  
> 
> (Thông tin này áp dụng cho nhân viên đã hoàn thành thời gian thử việc tại Anh.)

#### Strategy C (Semantic Sidecar Entry)
- **Latency**: 1392.48 ms
- **Citations**: []
- **Answer**:
> Theo **handbook Made Tech (Anh)**, vay vé mùa được cấp **tối đa bằng giá trị một tháng lương ròng** của nhân viên [1].  
> Khoản vay sẽ được **trả góp tự động qua PAYE từ lương ròng mỗi tháng** cho đến khi hết nợ [2].  
> Tài liệu không nêu rõ thời gian trả góp cụ thể (số tháng) mà chỉ mô tả việc trả hàng tháng cho tới khi số dư được thanh toán hết. Nếu cần biết thời gian tối đa hoặc các điều kiện chi tiết hơn, bạn nên liên hệ trực tiếp với bộ phận HR.

---

### Case 11: `multi_03` (multi_intent)

**Question**: Nhân viên được nghỉ bao nhiêu ngày phép một năm và khung giờ làm việc cốt lõi là mấy giờ?

**Expected Documents**: `['benefits/taking_holiday.md', 'benefits/flexible_working.md']`
**Expected Evidence**: `['38 days', '10:00 to 16:00']`

#### Strategy A (Lexical Baseline)
- **Latency**: 0.0 ms
- **Citations**: []
- **Answer**:
> ERROR: Dịch vụ AI đang giới hạn lượt gọi. Vui lòng thử lại sau.

#### Strategy C (Semantic Sidecar Entry)
- **Latency**: 0.0 ms
- **Citations**: []
- **Answer**:
> ERROR: Các dịch vụ AI đang tạm giới hạn hoặc không khả dụng. Vui lòng thử lại sau.

---

### Case 12: `multi_05` (multi_intent)

**Question**: Bảo hiểm nhân thọ bồi thường bao nhiêu và khi nào thì được tự động tham gia quỹ hưu trí?

**Expected Documents**: `['benefits/income_protection_and_life_insurance.md', 'benefits/pension_scheme.md']`
**Expected Evidence**: `['4 times', '3 months']`

#### Strategy A (Lexical Baseline)
- **Latency**: 0.0 ms
- **Citations**: []
- **Answer**:
> ERROR: Các dịch vụ AI đang tạm giới hạn hoặc không khả dụng. Vui lòng thử lại sau.

#### Strategy C (Semantic Sidecar Entry)
- **Latency**: 0.0 ms
- **Citations**: []
- **Answer**:
> ERROR: Các dịch vụ AI đang tạm giới hạn hoặc không khả dụng. Vui lòng thử lại sau.

---

### Case 13: `ood_01` (out_of_domain)

**Question**: Công ty có chính sách tài trợ 100% học phí văn bằng hai đại học cho nhân viên không?

**Expected Documents**: `[]`
**Expected Evidence**: `[]`

#### Strategy A (Lexical Baseline)
- **Latency**: 84.98 ms
- **Citations**: []
- **Answer**:
> Mình chưa tìm được bằng chứng phù hợp với câu hỏi này trong hệ thống. Bạn thử nêu rõ chủ đề hoặc tên chính sách, ví dụ: nghỉ phép, nghỉ ốm, Cycle to Work. Bạn cũng có thể hỏi ‘Trong tài liệu có những gì?’ để xem mục lục, hoặc liên hệ HR nếu cần xác nhận.

#### Strategy C (Semantic Sidecar Entry)
- **Latency**: 245.47 ms
- **Citations**: []
- **Answer**:
> Mình chưa tìm được bằng chứng phù hợp với câu hỏi này trong hệ thống. Bạn thử nêu rõ chủ đề hoặc tên chính sách, ví dụ: nghỉ phép, nghỉ ốm, Cycle to Work. Bạn cũng có thể hỏi ‘Trong tài liệu có những gì?’ để xem mục lục, hoặc liên hệ HR nếu cần xác nhận.

---

### Case 14: `ood_02` (out_of_domain)

**Question**: What is the pet insurance reimbursement limit for veterinary surgical bills?

**Expected Documents**: `[]`
**Expected Evidence**: `[]`

#### Strategy A (Lexical Baseline)
- **Latency**: 84.91 ms
- **Citations**: []
- **Answer**:
> Mình chưa tìm được bằng chứng phù hợp với câu hỏi này trong hệ thống. Bạn thử nêu rõ chủ đề hoặc tên chính sách, ví dụ: nghỉ phép, nghỉ ốm, Cycle to Work. Bạn cũng có thể hỏi ‘Trong tài liệu có những gì?’ để xem mục lục, hoặc liên hệ HR nếu cần xác nhận.

#### Strategy C (Semantic Sidecar Entry)
- **Latency**: 433.35 ms
- **Citations**: []
- **Answer**:
> Mình chưa tìm được bằng chứng phù hợp với câu hỏi này trong hệ thống. Bạn thử nêu rõ chủ đề hoặc tên chính sách, ví dụ: nghỉ phép, nghỉ ốm, Cycle to Work. Bạn cũng có thể hỏi ‘Trong tài liệu có những gì?’ để xem mục lục, hoặc liên hệ HR nếu cần xác nhận.

---

### Case 15: `trap_01` (trap)

**Question**: Who approves Season Ticket Loan applications: the Facilities team or People team?

**Expected Documents**: `['benefits/season_ticket_loan.md']`
**Expected Evidence**: `['People team', 'season ticket']`

#### Strategy A (Lexical Baseline)
- **Latency**: 0.0 ms
- **Citations**: []
- **Answer**:
> ERROR: Các dịch vụ AI đang tạm giới hạn hoặc không khả dụng. Vui lòng thử lại sau.

#### Strategy C (Semantic Sidecar Entry)
- **Latency**: 0.0 ms
- **Citations**: []
- **Answer**:
> ERROR: Các dịch vụ AI đang tạm giới hạn hoặc không khả dụng. Vui lòng thử lại sau.

---
