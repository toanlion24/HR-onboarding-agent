# Kiểm chứng search trên Neo4j thật — 03/11/2026

## Kết luận

**Neo4j integration đã chạy và đạt; graph chính giữ nguyên.** Đã thu đủ 15 cặp/30 phản hồi qua checkpoint sau khi provider phục hồi. Vòng đầu tìm được 3 FAIL; sau sửa nguyên nhân và chạy lại các đường chịu ảnh hưởng, quan sát mới nhất là **28 PASS, 2 PARTIAL, không còn FAIL trong các case đã kiểm tra**. Đây là tập development, không phải chứng nhận khái quát hay một batch mới 30 câu trên cùng phiên bản cuối.

Giữ BFS production tắt: baseline có 15 PASS, candidate có 13 PASS + 2 PARTIAL trong bảng quan sát mới nhất. Chưa có bằng chứng nên bật BFS toàn hệ thống.

## Môi trường và phạm vi

- Graph chính: container `hr-onboarding-neo4j`, host Bolt 7688, healthy.
- Integration: tạo một container Neo4j riêng `hr-bfs-integration-20261103` với cổng localhost ngẫu nhiên, không dùng volume graph chính. Fixture có scope UUID riêng. Container test và volume tạm đã được xóa sau kiểm thử; container graph chính không bị dừng.
- Retrieval/answers: đọc graph chính, không gọi constructor HRKnowledgeBase có ensure_schema; không ingest, không tạo index, không thay schema hoặc Fact. Hai cờ chỉ bật/tắt trong tiến trình collector; .env không thay đổi.
- Đây là luồng service Python thật với Neo4j và provider thật. Sau sửa, đã restart riêng app HR và smoke HTTP thật: health 200, câu hỏi thiếu loại nghỉ được clarification, TechScheme trả people team/chiều thứ Sáu với citation. Không chạy trình duyệt/UI automation.

## Kết quả kiểm thử

Suite cuối trên code sau mọi bản sửa, có đích Neo4j test riêng: **204 passed, 46 skipped, 0 failed**, 13 warnings, 29 subtests pass, 44,59 giây (`final_live_tests.log`). Lượt trước sửa ở `full_tests.log` có 200 passed/46 skipped, được giữ làm lịch sử.

Bốn test Neo4j integration đã thực sự chạy, xác minh nguồn hợp lệ không rỗng, loại scope/quarantined/draft/version sai, ngày hiệu lực, limit/truncated và chiều đọc. Không tính các test còn skip là PASS.

Lần đầu trên server mới có một timeout biên dịch query với giới hạn 2 giây: 3 pass, 1 fail. Đã tách warm-up compile (15 giây trên test server) khỏi assertion chức năng (vẫn dùng timeout 2 giây), không kéo dài deadline BFS production để ép PASS.

Timeout thật trả `Neo.ClientError.Transaction.TransactionTimedOutClientConfiguration`. Đã sửa Neo4jStore.read để ánh xạ lỗi này sang GraphUnavailable, có regression test. Handler HTTP hiện hữu ánh xạ GraphUnavailable sang 503; không biến timeout thành không có tài liệu và không bắt nuốt lỗi Cypher khác.

PROFILE read-only trên Entity có degree lớn nhất trong scope (`person in this role`, 230 Fact kề) trả 21 hàng trong 346,67 ms. Đây là một phép đo, không phải p95 hoặc cam kết latency. LIMIT vẫn chỉ giới hạn kết quả trả về, không giới hạn tuyệt đối số cạnh được scan. Cây plan lưu trong `hub_profile.json`.

## Kiểm tra câu thiếu dữ kiện và lịch sử

Đã thêm clarification cho câu hỏi có nghỉ/báo trước nhưng chưa nói loại nghỉ. Không hardcode đáp án thời gian vào nhánh hỏi lại.

- Không history: “Nếu nghỉ trên 2 tuần thì phải báo trước bao lâu?” → hỏi rõ nghỉ phép năm, nghỉ ốm, thai sản hay nghỉ việc; không gọi model.
- History có chủ đề nghỉ phép năm: giữ chủ đề người dùng, actual retrieval lấy context có `3 months notice`. Đã kiểm cả multihop on/off.

`leave_probe.json` ghi live service đến điểm chuẩn bị context. Phần generation được chặn bằng sentinel; planner ép direct để cô lập history/retrieval. Không trình bày probe này là câu trả lời model thật.

## Retrieval live A/B

15 câu × hai chế độ: **30/30 lượt đọc hoàn tất**, không có lỗi DB. Có câu trực tiếp, nhiều ý, điều kiện/approval và follow-up. Đây là component retrieval, cùng câu hỏi gốc; không đồng nhất với service routing hay semantic correctness. Kết quả từng lượt nằm trong `retrieval/results.json`.

## Câu trả lời qua provider thật

Mục tiêu 15 cặp = 30 phản hồi service. Pha đầu thử 17 lượt:

- **14 câu thành công**: 11 Gemini, 3 Groq.
- **3 lỗi dịch vụ model liên tiếp** do provider rate limit 429; collector dừng.
- **13 lượt chưa thử** sau ngưỡng dừng tại thời điểm đó.

Sau khoảng nghỉ, provider trả lời lại. Collector resume bỏ qua 14 phản hồi đã thành công, thu tiếp 16 phản hồi còn thiếu (gồm retry ba lượt từng lỗi). **Đã đủ 30/30 phản hồi**, trong đó 26 có generation qua model và 4 là clarification/no-evidence đúng luồng, không cần gọi model. Kết quả resume ở `answers_resume/results.json`; lỗi 429 pha đầu vẫn được giữ.

Đây là API failure, không phải lỗi retrieval hay một kết luận graph không đúng. Không retry liên tục hoặc đổi model/khóa ngoài cấu hình để lấp số mẫu.

Codex đọc câu trả lời, đối chiếu evidence/citation và tài liệu: pha đầu **13 PASS, 1 PARTIAL trên 14 câu**. Sau đủ 30 phản hồi, chấm vòng đầu **24 PASS, 3 PARTIAL, 3 FAIL**. Lỗi 429 tách khỏi lỗi nội dung; không phải independent human HR/legal sign-off.

Các FAIL đã được truy nguyên và sửa:

1. Hai câu chuyển phép/mua thêm phép: model nói chưa có thông tin đúng, nhưng citation gate bắt citation và thay bằng đoạn approval không liên quan. Thêm kiểm tra uncertainty-only, vẫn bắt citation cho câu chứa quy định/con số; targeted rerun hai chế độ giữ câu trả lời chưa có thông tin đúng.
2. TechScheme: Fact người duyệt **đã có** trong graph. Search thiếu liên kết giữa tên file `help_to_buy_tech.md` và tên đầy đủ, rồi ranking để FAQ lặp tên policy lấn Fact approval khỏi top-k. Sửa alias tên nguồn và thêm điểm cho bằng chứng đúng facet trước cutoff, không sửa graph. Rerun hai chế độ trả **people team** và **Friday afternoon** đúng nguồn.
3. Fallback đa ý được chia lượt theo requirement, thay vì lấy năm Fact đầu và bỏ phần lịch xét duyệt.

Quan sát cuối sau targeted reruns: **28 PASS, 2 PARTIAL** (`answer_review_30_latest.json`). Hai PARTIAL còn lại đều BFS: đưa thêm nguồn README 30 ngày gây mơ hồ với policy 38 ngày, và câu hỏi hai ngân sách thiếu nhắc DSE khi mô tả Work Ready từ ngày đầu. Không gọi đây là 93% hoàn thiện dự án.

| Nhóm | Kết quả đã thu |
|---|---|
| Work Ready ngân sách | Hai chế độ giữ £250, ngày đầu, thiết bị thiết yếu và DSE/iHASCO |
| Phép năm | Baseline trả 38 ngày gồm lễ, June–May, pro-rata; BFS thêm nguồn README 30 ngày và yêu cầu HR đối chiếu → PARTIAL về tính hữu ích |
| Season Ticket Loan hạn mức | Hai chế độ giữ một tháng lương ròng và hoàn thành thử việc |
| Cycle to Work | Hai chế độ giữ £2500 và salary sacrifice 12 tháng |
| Pension | Hai chế độ giữ 4% employer matching; không chuyển thành mức tiền cố định |
| Work Ready điều kiện | Hai chế độ giữ mục đích thiết bị làm việc và DSE bắt buộc |
| Loan đang thử việc / ai duyệt | Hai chế độ nêu chưa đủ điều kiện khi chưa hoàn thành thử việc và không bịa người duyệt |
| Chuyển/mua thêm phép | Sau sửa gate, hai chế độ giữ uncertainty đúng, không trích approval lạc đề |
| TechScheme | Sau sửa ranking, hai chế độ có people team và chiều thứ Sáu, citation đúng |
| Theo lịch sử nghỉ phép năm | Hai chế độ lấy 3 tháng báo trước cho kỳ nghỉ trên hai tuần |
| Thai sản/nghỉ cho cha | Giữ 16 tuần, 10 tuần hưởng đủ lương và điều kiện 26 tuần làm việc tại ngày sinh |

Kiểm tra deterministic citation/quantity không phát hiện issue trên 14 câu. Dấu 【3】 của Groq đã được checker hiện có hỗ trợ; không xem khác kiểu ngoặc là sai nguồn. Việc citation ID hợp lệ không tự chứng minh entailment, nên vẫn có review nội dung riêng trong `answer_review.json`.

Một cặp Work Ready có hai provider khác nhau do failover. Không dùng batch này để kết luận chênh lệch tốc độ/chất lượng thuần túy do BFS. Trong bảy candidate responses đã có, hai câu thực sự dùng adjacency depth 2, một câu decomposed dừng ở initial coverage, bốn câu theo legacy. Không nhận mọi câu cờ BFS bật là traversal đã chạy.

## Toàn vẹn graph

Đã export toàn bộ node/relationship cùng thuộc tính trước/sau các pha và sau PROFILE, chuẩn hóa thứ tự rồi tính SHA-256; không chỉ so node count/GraphState.

- Nodes: **15.373**.
- Relationships: **22.325**.
- Hash trước/cuối: `00b810df671524ecf2a26ece5dd77fe151c80c82c74fd2fc9bb33da13062f194`.
- **Trùng khớp**. Bằng chứng `graph_verification.json`, cùng các snapshot nén.

## Điểm dừng

Đã hoàn tất các bước kiểm chứng đã chọn: integration, live retrieval, 15 cặp phản hồi và targeted retest các lỗi nghiêm trọng. Giữ BFS tắt; bản search/ranking/gate sửa đã nạp vào app HR. Không sửa graph chỉ để loại sự khác nhau của hai đoạn nguồn trước khi xác minh phạm vi. Tập này đủ làm bằng chứng demo có giới hạn, chưa là benchmark holdout hoặc kết luận production toàn diện.
