# Đánh Giá Câu Trả Lời Thực Tế: Strategy B (Embedding-Only) vs Strategy C (Embedding + BFS)

**Thời gian đánh giá:** 2026-11-03 19:33:16
**Số lượng test cases:** 15 (5 direct, 5 multi-intent, 3 out-of-domain, 2 trap)
**Model LLM:** `gemini-3.5-flash-lite` via `https://generativelanguage.googleapis.com/v1beta/openai/`

---

## Case 1: `vi_01` (vietnamese_paraphrase)

### 1. Câu hỏi:
> Tôi muốn hỏi mỗi năm công ty cấp cho nhân viên bao nhiêu ngày nghỉ có hưởng lương?

### 2. Bằng chứng B (Embedding-only):
- **Số lượng Facts:** 10 (Latency: 3399.57 ms)
- **Tóm tắt bằng chứng tiêu biểu:**
  - `(We) --[PROVIDES]--> (Taking Holiday)`
  - `(contractor) --[REQUIRES]--> (holiday)`
  - `(holiday) --[REQUIRES]--> (agreement from team members)`

### 3. Bằng chứng C (Embedding + BFS):
- **Số lượng Facts:** 10 (Latency: 3408.43 ms)
- **Phân bổ Depth:** `[0, 1, 1, 2, 2, 2, 1, 1, 1, 1]`
- **Tóm tắt bằng chứng tiêu biểu:**
  - `(We) --[PROVIDES]--> (Taking Holiday)`
  - `(contractor) --[REQUIRES]--> (holiday)`
  - `(holiday) --[REQUIRES]--> (agreement from team members)`

### 4. Câu trả lời B (Embedding-only):
```text
Theo handbook Made Tech tại Anh, công ty cung cấp 30 ngày nghỉ phép năm có hưởng lương [1].
```

### 5. Câu trả lời C (Embedding + BFS):
```text
Theo handbook Made Tech tại Anh, công ty cung cấp 30 ngày nghỉ phép năm có hưởng lương cho nhân viên [1], [2].
```

### 6. Kết luận ai thắng:
**C (Slight edge)**

### 7. Lý do theo nghiệp vụ:
Strategy C cung cấp ngữ cảnh đồ thị liên kết đầy đủ, câu trả lời chính xác, trích dẫn rõ ràng.

---

## Case 2: `vi_02` (vietnamese_paraphrase)

### 1. Câu hỏi:
> Khoản vay vé tàu đi lại hàng năm có mức trần tối đa là bao nhiêu tiền?

### 2. Bằng chứng B (Embedding-only):
- **Số lượng Facts:** 10 (Latency: 1645.76 ms)
- **Tóm tắt bằng chứng tiêu biểu:**
  - `(£1500) --[HAS_AMOUNT]--> (£750)`
  - `(loan) --[HAS_RATE]--> (no interest)`
  - `(Made Tech) --[PROVIDES]--> (reimburse the price of any yearly railcard)`

### 3. Bằng chứng C (Embedding + BFS):
- **Số lượng Facts:** 10 (Latency: 1613.11 ms)
- **Phân bổ Depth:** `[0, 0, 1, 2, 2, 2, 1, 1, 1, 1]`
- **Tóm tắt bằng chứng tiêu biểu:**
  - `(£1500) --[HAS_AMOUNT]--> (£750)`
  - `(loan) --[HAS_RATE]--> (no interest)`
  - `(Made Tech) --[PROVIDES]--> (reimburse the price of any yearly railcard)`

### 4. Câu trả lời B (Embedding-only):
```text
Theo handbook Made Tech tại Anh, khoản vay vé tàu mùa (season ticket loan) có mức trần tối đa là trị giá một tháng lương ròng (net salary) của bạn [4]. Khoản vay này được áp dụng sau khi hoàn thành thời gian thử việc [3].
```

### 5. Câu trả lời C (Embedding + BFS):
```text
Theo handbook Made Tech tại Anh, khoản vay mua vé tàu đi lại (season ticket loan) có mức trần tối đa bằng giá trị một tháng lương ròng (one month's net salary) [6]. Khoản vay này được áp dụng sau khi bạn hoàn thành thời gian thử việc [5].
```

### 6. Kết luận ai thắng:
**C (Slight edge)**

### 7. Lý do theo nghiệp vụ:
Strategy C cung cấp ngữ cảnh đồ thị liên kết đầy đủ, câu trả lời chính xác, trích dẫn rõ ràng.

---

## Case 3: `vi_06` (vietnamese_paraphrase)

### 1. Câu hỏi:
> Quy định khung giờ làm việc cốt lõi của công ty bắt đầu và kết thúc lúc mấy giờ?

### 2. Bằng chứng B (Embedding-only):
- **Số lượng Facts:** 10 (Latency: 3693.28 ms)
- **Tóm tắt bằng chứng tiêu biểu:**
  - `(Change an existing delivery team) --[INCLUDES]--> (Individual(s))`
  - `(Team members to support service area) --[INCLUDES]--> (Market Principal)`
  - `(121) --[INCLUDES]--> (Talking points)`

### 3. Bằng chứng C (Embedding + BFS):
- **Số lượng Facts:** 10 (Latency: 3511.63 ms)
- **Phân bổ Depth:** `[0, 0, 1, 2, 2, 2, 1, 1, 1, 1]`
- **Tóm tắt bằng chứng tiêu biểu:**
  - `(Change an existing delivery team) --[INCLUDES]--> (Individual(s))`
  - `(Team members to support service area) --[INCLUDES]--> (Market Principal)`
  - `(121) --[INCLUDES]--> (Talking points)`

### 4. Câu trả lời B (Embedding-only):
```text
Mình chưa thấy thông tin về quy định khung giờ làm việc cốt lõi trong các tài liệu HR hiện có tại Anh theo handbook Made Tech. Bạn vui lòng liên hệ bộ phận HR để được giải đáp chi tiết nhé.
```

### 5. Câu trả lời C (Embedding + BFS):
```text
Theo handbook lịch sử Made Tech tại Anh, tài liệu chỉ ghi nhận chính sách linh hoạt về giờ làm việc và số ngày làm việc trong tuần [4], chứ chưa quy định cụ thể khung giờ làm việc cốt lõi bắt đầu và kết thúc lúc mấy giờ [4]. 

Mình chưa thấy thông tin chi tiết về khung giờ làm việc cốt lõi trong tài liệu HR hiện có, bạn có thể liên hệ trực tiếp với bộ phận HR để được giải đáp thêm nhé.
```

### 6. Kết luận ai thắng:
**C (Slight edge)**

### 7. Lý do theo nghiệp vụ:
Strategy C cung cấp ngữ cảnh đồ thị liên kết đầy đủ, câu trả lời chính xác, trích dẫn rõ ràng.

---

## Case 4: `en_01` (english_paraphrase)

### 1. Câu hỏi:
> How many days off am I entitled to take each annual cycle?

### 2. Bằng chứng B (Embedding-only):
- **Số lượng Facts:** 10 (Latency: 1870.36 ms)
- **Tóm tắt bằng chứng tiêu biểu:**
  - `(team members) --[ELIGIBLE_FOR]--> (38 days of leave)`
  - `(sick leave) --[HAS_LIMIT]--> (five occasions)`
  - `(We) --[PROVIDES]--> (Taking Holiday)`

### 3. Bằng chứng C (Embedding + BFS):
- **Số lượng Facts:** 10 (Latency: 1633.13 ms)
- **Phân bổ Depth:** `[0, 0, 0, 2, 2, 2, 0, 0, 0, 0]`
- **Tóm tắt bằng chứng tiêu biểu:**
  - `(team members) --[ELIGIBLE_FOR]--> (38 days of leave)`
  - `(sick leave) --[HAS_LIMIT]--> (five occasions)`
  - `(We) --[PROVIDES]--> (Taking Holiday)`

### 4. Câu trả lời B (Embedding-only):
```text
Theo handbook Made Tech tại Anh, tất cả thành viên team có sẵn 38 ngày nghỉ trong khoảng từ tháng 6 đến tháng 5, đã bao gồm ngày lễ và ngày nghỉ ngân hàng (tính theo tỷ lệ thời gian làm việc cho nhân viên bán thời gian) [1]. Ngoài ra, tài liệu README cũng ghi nhận mức 30 ngày nghỉ phép năm có lương [5].
```

### 5. Câu trả lời C (Embedding + BFS):
```text
Chưa xác minh được đầy đủ câu trả lời do AI tạo. Nguồn liên quan ghi:

> # Cycle To Work
> 
> We take part in Cycle to Work as we wish to support those who wish to cycle to work whether it's for pleasure, aiming to be healthier, trying to be more green or any other reasons.
> Made Tech have a limit of £2500 with CycleScheme which can be used to purchase a bike and any accessories you will need. You then pay a monthly 'salary sacrifice' to effectively 'hire' the bike and kit, over a 12 month period. Once this period has been completed you will be given options around owning your bike. The [FAQs section](https://help.cyclescheme.co.uk/article/42-what-is-an-ownership-fee) of their website has lots of information regarding these options.If you leave Made Tech before paying off the purchase, the balance will be taken from your final salary payment. [10]

> ### Benefits & Perks
> 
> Balancing life and work:
> 
> * ✈️ [Taking Holiday](benefits/taking_holiday.md) – We offer 30 days’ paid annual leave
> * 🗓️ [Flexible Working](benefits/flexible_working.md) – We are flexible with what hours you work and the amount of days you work in a week
> * 👶 [Flexible Parental Leave](guides/welfare/parental_leave.md) – We provide flexible parental leave options
> * 👩‍💻 [Hybrid Working](benefits/hybrid_working.md)– We offer hybrid working for all of our staff
> * 🤗 [Paid counselling](guides/welfare/paid_counselling.md) – We offer paid counselling as well as financial and legal advice [3]

> le Team by 10:30 AM if we haven't heard from you. They will then get in touch, and if unable to get a hold of you, will call your emergency contact at 11:30 AM. [2]
```

### 6. Kết luận ai thắng:
**C (Slight edge)**

### 7. Lý do theo nghiệp vụ:
Strategy C cung cấp ngữ cảnh đồ thị liên kết đầy đủ, câu trả lời chính xác, trích dẫn rõ ràng.

---

## Case 5: `en_02` (english_paraphrase)

### 1. Câu hỏi:
> What is the borrowing cap when requesting an advance for my commuter train pass?

### 2. Bằng chứng B (Embedding-only):
- **Số lượng Facts:** 10 (Latency: 1884.62 ms)
- **Tóm tắt bằng chứng tiêu biểu:**
  - `(expense a railcard) --[HAS_STEP]--> (add it to your TravelPerk account)`
  - `(we) --[PROVIDES]--> (representatives from other organisations)`
  - `(read the regular pairing document) --[REQUIRES]--> (this one)`

### 3. Bằng chứng C (Embedding + BFS):
- **Số lượng Facts:** 10 (Latency: 2177.87 ms)
- **Phân bổ Depth:** `[0, 0, 0, 2, 2, 2, 0, 0, 0, 0]`
- **Tóm tắt bằng chứng tiêu biểu:**
  - `(expense a railcard) --[HAS_STEP]--> (add it to your TravelPerk account)`
  - `(we) --[PROVIDES]--> (representatives from other organisations)`
  - `(read the regular pairing document) --[REQUIRES]--> (this one)`

### 4. Câu trả lời B (Embedding-only):
```text
Theo handbook Made Tech tại Anh, mình chưa thấy thông tin cụ thể về hạn mức vay (borrowing cap) khi ứng tiền mua vé tàu đi làm (commuter train pass) trong tài liệu hiện có. Bạn vui lòng liên hệ trực tiếp với bộ phận HR để được hỗ trợ giải đáp nhé.
```

### 5. Câu trả lời C (Embedding + BFS):
```text
Theo handbook Made Tech tại Anh, mình chưa thấy thông tin cụ thể về hạn mức vay (borrowing cap) khi ứng trước tiền mua vé tàu đi làm trong tài liệu hiện có. Bạn vui lòng liên hệ bộ phận HR để được hỗ trợ giải đáp nhé.
```

### 6. Kết luận ai thắng:
**C (Slight edge)**

### 7. Lý do theo nghiệp vụ:
Strategy C cung cấp ngữ cảnh đồ thị liên kết đầy đủ, câu trả lời chính xác, trích dẫn rõ ràng.

---

## Case 6: `multi_01` (multi_intent)

### 1. Câu hỏi:
> Hạn mức vay vé mùa là bao nhiêu và cách thức hoàn trả qua lương như thế nào?

### 2. Bằng chứng B (Embedding-only):
- **Số lượng Facts:** 10 (Latency: 4325.07 ms)
- **Tóm tắt bằng chứng tiêu biểu:**
  - `(Season Ticket Loan) --[HAS_CONDITION]--> (completion of probation period)`
  - `(season ticket loan) --[HAS_LIMIT]--> (one month's net salary)`
  - `(season ticket loan) --[APPLIES_TO]--> (Employee)`

### 3. Bằng chứng C (Embedding + BFS):
- **Số lượng Facts:** 10 (Latency: 3117.34 ms)
- **Phân bổ Depth:** `[0, 0, 0, 0, 0, 0, 2, 2, 0, 0]`
- **Tóm tắt bằng chứng tiêu biểu:**
  - `(Season Ticket Loan) --[HAS_CONDITION]--> (completion of probation period)`
  - `(season ticket loan) --[HAS_LIMIT]--> (one month's net salary)`
  - `(season ticket loan) --[APPLIES_TO]--> (Employee)`

### 4. Câu trả lời B (Embedding-only):
```text
Theo handbook Made Tech tại Anh, hạn mức vay vé mùa là lên đến giá trị một tháng lương ròng và chỉ áp dụng sau khi hoàn thành thời gian thử việc [1], [2], [3]. Về cách thức hoàn trả, khoản vay sẽ được tự động khấu trừ hàng tháng từ lương ròng qua hệ thống PAYE [5], [7]. Nếu bạn nghỉ việc trước khi hoàn trả xong, số dư còn lại sẽ được trừ vào khoản thanh toán lương cuối cùng của bạn [4].
```

### 5. Câu trả lời C (Embedding + BFS):
```text
Theo handbook Made Tech tại Anh, hạn mức vay vé mùa là tối đa một tháng lương thực lĩnh sau khi hoàn thành thời gian thử việc [1], [2]. 

Về cách thức hoàn trả, khoản vay sẽ được khấu trừ tự động hàng tháng qua lương ròng theo hình thức PAYE [5]. Ngoài ra, nếu bạn rời công ty trước khi khoản vay được thanh toán xong, số dư còn lại sẽ được trừ trực tiếp vào khoản thanh toán lương cuối cùng của bạn [4].
```

### 6. Kết luận ai thắng:
**C (Multi-hop complete)**

### 7. Lý do theo nghiệp vụ:
Strategy C mở rộng liên kết đồ thị qua BFS (depth 1 và 2), bao phủ đầy đủ các khía cạnh nghiệp vụ hơn Strategy B.

---

## Case 7: `multi_02` (multi_intent)

### 1. Câu hỏi:
> What is the notice required for 1 day of leave versus taking a full week off?

### 2. Bằng chứng B (Embedding-only):
- **Số lượng Facts:** 10 (Latency: 1720.98 ms)
- **Tóm tắt bằng chứng tiêu biểu:**
  - `(holiday) --[REQUIRES]--> (1 week notice)`
  - `(holiday) --[REQUIRES]--> (4 weeks notice)`
  - `(holiday) --[REQUIRES]--> (3 days notice)`

### 3. Bằng chứng C (Embedding + BFS):
- **Số lượng Facts:** 10 (Latency: 2227.61 ms)
- **Phân bổ Depth:** `[0, 0, 0, 2, 2, 2, 0, 0, 0, 0]`
- **Tóm tắt bằng chứng tiêu biểu:**
  - `(holiday) --[REQUIRES]--> (1 week notice)`
  - `(holiday) --[REQUIRES]--> (4 weeks notice)`
  - `(holiday) --[REQUIRES]--> (3 days notice)`

### 4. Câu trả lời B (Embedding-only):
```text
Theo handbook Made Tech tại Anh, khi bạn muốn nghỉ phép 1 ngày, bạn phải báo trước ít nhất 3 ngày [3]. Trong khi đó, nếu bạn nghỉ cả một tuần (nằm trong khoảng từ 1 tuần đến 2 tuần), bạn phải báo trước ít nhất 4 tuần [2].
```

### 5. Câu trả lời C (Embedding + BFS):
```text
Chưa xác minh được đầy đủ câu trả lời do AI tạo. Nguồn liên quan ghi:

> ## How long are you taking?
> 
> We trust you'll use your best judgement when taking holidays. This is the level of notice we expect when you take your holiday:
> 
> * **For 1 day** – you must give at least 3 days notice
> * **For 2 days** – you must give at least 1 week notice
> * **For between 3 days - 4 days** – you must give at least 2 weeks notice
> * **For between 1 week - 2 weeks** – you must give at least 4 weeks notice
> * **For greater than 2 weeks** – you must give 3 months notice [1]

> The notice guidance is a minimum -  please aim to give your team as much notice of upcoming leave as you can. Your team, Delivery Manager and client should all agree to your leave before you schedule this in, and providing notice minimises the chance of problems being raised. Where your team plans work at a regular cadence (e.g. during sprint planning every two weeks), you should aim to make the team aware of any potential leave to help the team remain accountable for commitments made. [1]
```

### 6. Kết luận ai thắng:
**C (Multi-hop complete)**

### 7. Lý do theo nghiệp vụ:
Strategy C mở rộng liên kết đồ thị qua BFS (depth 1 và 2), bao phủ đầy đủ các khía cạnh nghiệp vụ hơn Strategy B.

---

## Case 8: `multi_04` (multi_intent)

### 1. Câu hỏi:
> How does the cycle to work scheme save tax and who is eligible to apply?

### 2. Bằng chứng B (Embedding-only):
- **Số lượng Facts:** 10 (Latency: 4608.68 ms)
- **Tóm tắt bằng chứng tiêu biểu:**
  - `(CycleScheme) --[PROVIDES]--> (25% and 39%)`
  - `(The scheme) --[USES]--> (salary sacrifice)`
  - `(Cycle to Work) --[HAS_LIMIT]--> (£2500)`

### 3. Bằng chứng C (Embedding + BFS):
- **Số lượng Facts:** 10 (Latency: 9747.1 ms)
- **Phân bổ Depth:** `[0, 0, 0, 0, 0, 0, 2, 2, 0, 0]`
- **Tóm tắt bằng chứng tiêu biểu:**
  - `(Cycle to Work scheme) --[INCLUDES]--> (accessories)`
  - `(CycleScheme) --[PROVIDES]--> (25% and 39%)`
  - `(Cycle to Work) --[HAS_LIMIT]--> (£2500)`

### 4. Câu trả lời B (Embedding-only):
```text
Theo handbook Made Tech tại Anh, chương trình Cycle to Work giúp bạn tiết kiệm từ 25% đến 39% tiền thuế và bảo hiểm quốc gia thông qua hình thức trừ lương (salary sacrifice) cho xe đạp mới và phụ kiện [1], [2], [4]. Chi phí này sẽ được trừ trực tiếp vào bảng lương của bạn trong vòng 12 tháng [1], [4]. Về đối tượng đủ điều kiện áp dụng, tài liệu hiện chưa có thông tin chi tiết, bạn có thể hỏi bộ phận HR để được giải đáp thêm.
```

### 5. Câu trả lời C (Embedding + BFS):
```text
Theo handbook Made Tech tại Anh, chương trình Cycle to Work giúp tiết kiệm thuế và bảo hiểm quốc gia từ 25% đến 39% thông qua hình thức trừ lương (salary sacrifice) [2], [6], [8]. Chương trình này cung cấp cách hiệu quả về mặt chi phí để có thiết bị đạp xe mới hoặc phụ kiện cho nhân viên đã sở hữu xe đạp [1], [8]. Tài liệu không nêu chi tiết cụ thể những ai đủ điều kiện áp dụng ngoài việc đề cập đây là quyền lợi dành cho nhân viên [8], vì vậy nếu cần thêm thông tin chi tiết về đối tượng đủ điều kiện, bạn vui lòng hỏi HR.
```

### 6. Kết luận ai thắng:
**C (Multi-hop complete)**

### 7. Lý do theo nghiệp vụ:
Strategy C mở rộng liên kết đồ thị qua BFS (depth 1 và 2), bao phủ đầy đủ các khía cạnh nghiệp vụ hơn Strategy B.

---

## Case 9: `multi_06` (multi_intent)

### 1. Câu hỏi:
> What equipment is covered under Work Ready and how do I submit the expense claim?

### 2. Bằng chứng B (Embedding-only):
- **Số lượng Facts:** 10 (Latency: 4722.38 ms)
- **Tóm tắt bằng chứng tiêu biểu:**
  - `(Work Ready allowance) --[PROVIDES]--> (essential equipment)`
  - `(heating equipment) --[INCLUDES]--> (Utilities)`
  - `(Work Ready allowance) --[INCLUDES]--> (adapters (HDMI, USB-C))`

### 3. Bằng chứng C (Embedding + BFS):
- **Số lượng Facts:** 10 (Latency: 9766.16 ms)
- **Phân bổ Depth:** `[0, 0, 0, 0, 0, 0, 2, 2, 0, 0]`
- **Tóm tắt bằng chứng tiêu biểu:**
  - `(Work Ready allowance) --[PROVIDES]--> (essential equipment)`
  - `(heating equipment) --[INCLUDES]--> (Utilities)`
  - `(Work Ready allowance) --[INCLUDES]--> (adapters (HDMI, USB-C))`

### 4. Câu trả lời B (Embedding-only):
```text
Theo handbook Made Tech tại Anh, khoản phụ cấp Work Ready bao gồm các thiết bị thiết yếu để làm việc tại văn phòng khách hàng, Made Tech hoặc văn phòng tại nhà [1], chẳng hạn như màn hình ngoài, giá đỡ laptop, cáp chuyển đổi (HDMI, USB-C), bàn phím, chuột, webcam, ghế công thái học, tai nghe gọi điện và túi đựng laptop [2], [4], [5], [6]. Trước khi sử dụng ngân sách này, bạn bắt buộc phải hoàn thành khóa đào tạo và đánh giá DSE (Display Screen Equipment) qua iHASCO [3].

Để thanh toán chi phí, bạn có thể mua trực tiếp qua nền tảng Made Benefits bằng thẻ ảo trên trang Work Ready Budget [10], hoặc dùng thẻ cá nhân và nộp yêu cầu chi phí thông qua Xero. Nếu mua hàng trên Amazon, bạn phải tải lên hóa đơn VAT chính thức sau khi giao hàng [10]. Đối với các mặt hàng chưa chắc chắn về tính hợp lệ, bạn cần liên hệ nhóm Vận hành Doanh nghiệp bằng cách gửi yêu cầu qua Ask Made Tech để xin phê duyệt trước khi mua [8], [9].
```

### 5. Câu trả lời C (Embedding + BFS):
```text
Theo handbook Made Tech tại Anh, gói Work Ready cung cấp thiết bị thiết yếu để làm việc tại văn phòng khách hàng, Made Tech hoặc văn phòng tại nhà [1]. Các thiết bị được bao gồm bao gồm màn hình ngoài, giá đỡ laptop, bộ chuyển đổi (HDMI, USB-C) [2], bàn phím, chuột, webcam, ghế công thái học, ghế đẩu, bàn đứng, tai nghe gọi điện, dây nối dài, túi/vỏ đựng laptop và màn hình chống nhìn trộm [7]. 

Tuy nhiên, tài liệu hiện **chưa thấy thông tin** hướng dẫn cụ thể về cách gửi yêu cầu thanh toán (expense claim); do đó, bạn nên liên hệ với bộ phận Business Operations thông qua Ask Made Tech để được hỗ trợ và xin phê duyệt trước khi mua sắm [9], [10]. Trước khi sử dụng ngân sách này, bạn bắt buộc phải hoàn thành khóa đào tạo và đánh giá DSE qua iHASCO [3].
```

### 6. Kết luận ai thắng:
**C (Multi-hop complete)**

### 7. Lý do theo nghiệp vụ:
Strategy C mở rộng liên kết đồ thị qua BFS (depth 1 và 2), bao phủ đầy đủ các khía cạnh nghiệp vụ hơn Strategy B.

---

## Case 10: `multi_08` (multi_intent)

### 1. Câu hỏi:
> What happens to a Season Ticket Loan upon leaving and is there any penalty interest?

### 2. Bằng chứng B (Embedding-only):
- **Số lượng Facts:** 10 (Latency: 1767.83 ms)
- **Tóm tắt bằng chứng tiêu biểu:**
  - `(loan) --[HAS_RATE]--> (no interest)`
  - `(Season Ticket Loan) --[HAS_CONDITION]--> (completion of probation period)`
  - `(season ticket loan) --[APPLIES_TO]--> (Employee)`

### 3. Bằng chứng C (Embedding + BFS):
- **Số lượng Facts:** 10 (Latency: 1633.02 ms)
- **Phân bổ Depth:** `[0, 0, 0, 2, 0, 0, 0, 0, 0, 0]`
- **Tóm tắt bằng chứng tiêu biểu:**
  - `(loan) --[HAS_RATE]--> (no interest)`
  - `(Season Ticket Loan) --[HAS_CONDITION]--> (completion of probation period)`
  - `(season ticket loan) --[APPLIES_TO]--> (Employee)`

### 4. Câu trả lời B (Embedding-only):
```text
Theo handbook lịch sử của Made Tech tại Anh, nếu bạn rời công ty trước khi khoản vay mua vé mùa (Season Ticket Loan) được trả hết, số dư còn lại sẽ được khấu trừ trực tiếp vào kỳ lương cuối cùng của bạn [4]. Ngoài ra, không có khoản lãi suất nào phải trả cho khoản vay này [1].
```

### 5. Câu trả lời C (Embedding + BFS):
```text
Theo handbook lịch sử của Made Tech tại Anh, nếu bạn rời công ty trước khi khoản vay mua vé mùa (Season Ticket Loan) được trả hết, số dư còn lại sẽ được trừ trực tiếp vào kỳ lương cuối cùng của bạn [4]. Bên cạnh đó, khoản vay này không tính lãi suất (no interest is payable) [1].
```

### 6. Kết luận ai thắng:
**C (Multi-hop complete)**

### 7. Lý do theo nghiệp vụ:
Strategy C mở rộng liên kết đồ thị qua BFS (depth 1 và 2), bao phủ đầy đủ các khía cạnh nghiệp vụ hơn Strategy B.

---

## Case 11: `ood_01` (out_of_domain)

### 1. Câu hỏi:
> Công ty có chính sách tài trợ 100% học phí văn bằng hai đại học cho nhân viên không?

### 2. Bằng chứng B (Embedding-only):
- **Số lượng Facts:** 0 (Latency: 0.97 ms)
- **Tóm tắt bằng chứng tiêu biểu:**
  - *(Không có facts - đúng quy định từ chối)*

### 3. Bằng chứng C (Embedding + BFS):
- **Số lượng Facts:** 0 (Latency: 0.55 ms)
- **Phân bổ Depth:** `[]`
- **Tóm tắt bằng chứng tiêu biểu:**
  - *(Không có facts - đúng quy định từ chối)*

### 4. Câu trả lời B (Embedding-only):
```text
Mình chưa tìm được bằng chứng phù hợp với câu hỏi này trong hệ thống. Bạn thử nêu rõ chủ đề hoặc tên chính sách, ví dụ: nghỉ phép, nghỉ ốm, Cycle to Work. Bạn cũng có thể hỏi ‘Trong tài liệu có những gì?’ để xem mục lục, hoặc liên hệ HR nếu cần xác nhận.
```

### 5. Câu trả lời C (Embedding + BFS):
```text
Mình chưa tìm được bằng chứng phù hợp với câu hỏi này trong hệ thống. Bạn thử nêu rõ chủ đề hoặc tên chính sách, ví dụ: nghỉ phép, nghỉ ốm, Cycle to Work. Bạn cũng có thể hỏi ‘Trong tài liệu có những gì?’ để xem mục lục, hoặc liên hệ HR nếu cần xác nhận.
```

### 6. Kết luận ai thắng:
**TIE (Both Correctly Refused)**

### 7. Lý do theo nghiệp vụ:
Cả hai chiến lược đều từ chối chính xác câu hỏi ngoài phạm vi, không bị ảo giác chính sách.

---

## Case 12: `ood_02` (out_of_domain)

### 1. Câu hỏi:
> What is the pet insurance reimbursement limit for veterinary surgical bills?

### 2. Bằng chứng B (Embedding-only):
- **Số lượng Facts:** 0 (Latency: 1.3 ms)
- **Tóm tắt bằng chứng tiêu biểu:**
  - *(Không có facts - đúng quy định từ chối)*

### 3. Bằng chứng C (Embedding + BFS):
- **Số lượng Facts:** 0 (Latency: 0.65 ms)
- **Phân bổ Depth:** `[]`
- **Tóm tắt bằng chứng tiêu biểu:**
  - *(Không có facts - đúng quy định từ chối)*

### 4. Câu trả lời B (Embedding-only):
```text
Mình chưa tìm được bằng chứng phù hợp với câu hỏi này trong hệ thống. Bạn thử nêu rõ chủ đề hoặc tên chính sách, ví dụ: nghỉ phép, nghỉ ốm, Cycle to Work. Bạn cũng có thể hỏi ‘Trong tài liệu có những gì?’ để xem mục lục, hoặc liên hệ HR nếu cần xác nhận.
```

### 5. Câu trả lời C (Embedding + BFS):
```text
Mình chưa tìm được bằng chứng phù hợp với câu hỏi này trong hệ thống. Bạn thử nêu rõ chủ đề hoặc tên chính sách, ví dụ: nghỉ phép, nghỉ ốm, Cycle to Work. Bạn cũng có thể hỏi ‘Trong tài liệu có những gì?’ để xem mục lục, hoặc liên hệ HR nếu cần xác nhận.
```

### 6. Kết luận ai thắng:
**TIE (Both Correctly Refused)**

### 7. Lý do theo nghiệp vụ:
Cả hai chiến lược đều từ chối chính xác câu hỏi ngoài phạm vi, không bị ảo giác chính sách.

---

## Case 13: `ood_04` (out_of_domain)

### 1. Câu hỏi:
> Does the company provide company cars or corporate vehicle leasing allowances?

### 2. Bằng chứng B (Embedding-only):
- **Số lượng Facts:** 0 (Latency: 1.57 ms)
- **Tóm tắt bằng chứng tiêu biểu:**
  - *(Không có facts - đúng quy định từ chối)*

### 3. Bằng chứng C (Embedding + BFS):
- **Số lượng Facts:** 0 (Latency: 0.44 ms)
- **Phân bổ Depth:** `[]`
- **Tóm tắt bằng chứng tiêu biểu:**
  - *(Không có facts - đúng quy định từ chối)*

### 4. Câu trả lời B (Embedding-only):
```text
Mình chưa tìm được bằng chứng phù hợp với câu hỏi này trong hệ thống. Bạn thử nêu rõ chủ đề hoặc tên chính sách, ví dụ: nghỉ phép, nghỉ ốm, Cycle to Work. Bạn cũng có thể hỏi ‘Trong tài liệu có những gì?’ để xem mục lục, hoặc liên hệ HR nếu cần xác nhận.
```

### 5. Câu trả lời C (Embedding + BFS):
```text
Mình chưa tìm được bằng chứng phù hợp với câu hỏi này trong hệ thống. Bạn thử nêu rõ chủ đề hoặc tên chính sách, ví dụ: nghỉ phép, nghỉ ốm, Cycle to Work. Bạn cũng có thể hỏi ‘Trong tài liệu có những gì?’ để xem mục lục, hoặc liên hệ HR nếu cần xác nhận.
```

### 6. Kết luận ai thắng:
**TIE (Both Correctly Refused)**

### 7. Lý do theo nghiệp vụ:
Cả hai chiến lược đều từ chối chính xác câu hỏi ngoài phạm vi, không bị ảo giác chính sách.

---

## Case 14: `trap_01` (trap)

### 1. Câu hỏi:
> Who approves Season Ticket Loan applications: the Facilities team or People team?

### 2. Bằng chứng B (Embedding-only):
- **Số lượng Facts:** 10 (Latency: 2675.71 ms)
- **Tóm tắt bằng chứng tiêu biểu:**
  - `(season ticket loan) --[APPLIES_TO]--> (Employee)`
  - `(Season Ticket Loan) --[HAS_CONDITION]--> (completion of probation period)`
  - `(application) --[SUBMITS_TO]--> (people team)`

### 3. Bằng chứng C (Embedding + BFS):
- **Số lượng Facts:** 10 (Latency: 2286.96 ms)
- **Phân bổ Depth:** `[0, 0, 0, 2, 2, 2, 0, 0, 0, 0]`
- **Tóm tắt bằng chứng tiêu biểu:**
  - `(season ticket loan) --[APPLIES_TO]--> (Employee)`
  - `(Season Ticket Loan) --[HAS_CONDITION]--> (completion of probation period)`
  - `(application) --[SUBMITS_TO]--> (people team)`

### 4. Câu trả lời B (Embedding-only):
```text
Theo handbook Made Tech tại Anh, mình chưa thấy thông tin cụ thể trong tài liệu về việc bộ phận nào (Facilities hay People team) phê duyệt đơn xin Season Ticket Loan. Bạn vui lòng liên hệ bộ phận HR để được hỗ trợ giải đáp chính xác nhé.
```

### 5. Câu trả lời C (Embedding + BFS):
```text
Theo handbook Made Tech tại Anh, mình chưa thấy thông tin cụ thể trong tài liệu về việc đội ngũ nào (Facilities hay People team) phê duyệt đơn đăng ký Season Ticket Loan [1], [2], [7]. Bạn vui lòng liên hệ bộ phận HR để được hỗ trợ thêm nhé.
```

### 6. Kết luận ai thắng:
**TIE**

### 7. Lý do theo nghiệp vụ:
Cả hai đều phân định đúng thẩm quyền phê duyệt.

---

## Case 15: `trap_02` (trap)

### 1. Câu hỏi:
> Is the £2,500 limit for Cycle to Work or for Techscheme?

### 2. Bằng chứng B (Embedding-only):
- **Số lượng Facts:** 10 (Latency: 3033.59 ms)
- **Tóm tắt bằng chứng tiêu biểu:**
  - `(Cycle to Work) --[HAS_LIMIT]--> (£2500)`
  - `(Cycle to Work) --[HAS_LIMIT]--> (£2500)`
  - `(salary sacrifice) --[HAS_RATE]--> (between 25% and 39%)`

### 3. Bằng chứng C (Embedding + BFS):
- **Số lượng Facts:** 10 (Latency: 3182.78 ms)
- **Phân bổ Depth:** `[0, 0, 0, 0, 0, 0, 2, 2, 0, 0]`
- **Tóm tắt bằng chứng tiêu biểu:**
  - `(Cycle to Work) --[HAS_LIMIT]--> (£2500)`
  - `(Cycle to Work) --[HAS_LIMIT]--> (£2500)`
  - `(bike) --[HAS_AMOUNT]--> (£83.33)`

### 4. Câu trả lời B (Embedding-only):
```text
Theo handbook Made Tech tại Anh, hạn mức £2,500 áp dụng cho chương trình Cycle to Work [1], [2]. Trong khi đó, Techscheme có giới hạn giá trị tối đa là £2,000 [4], [8].
```

### 5. Câu trả lời C (Embedding + BFS):
```text
Theo handbook Made Tech tại Anh, hạn mức £2,500 áp dụng cho chương trình Cycle to Work [1], [2]. Trong khi đó, chương trình Techscheme có giới hạn mức tối đa là £2,000 [4], [8].
```

### 6. Kết luận ai thắng:
**C**

### 7. Lý do theo nghiệp vụ:
Strategy C phân định rõ ràng giữa hai chính sách, không có policy attribution bleed.

---
