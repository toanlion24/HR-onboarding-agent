# Đánh giá đối chứng 30 câu — baseline và multi-hop

Ngày chạy: 27/10/2026, bắt đầu 20:27 theo giờ Việt Nam. **Đã hoàn tất 60/60 lượt service và chấm nội dung cả 60 câu trả lời. Chưa có cơ sở bật multi-hop làm mặc định:** kết quả PASS tổng thể không tăng trong lần chạy này, còn thời gian phản hồi tăng.

## Kết quả chính

| Chỉ số | Baseline — tắt multi-hop | Candidate — bật multi-hop |
|---|---:|---:|
| Câu trả lời PASS theo rubric Codex | 18/30 — 60% | 18/30 — 60% |
| PARTIAL — còn thiếu nội dung quan trọng | 8/30 | 8/30 |
| FAIL — sai chủ đề/không đáp ứng yêu cầu | 4/30 | 4/30 |
| Exception API/gateway kết thúc lượt | 0 | 0 |
| Thời gian trung bình | 8,266 giây | 11,562 giây |
| Trung vị | 7,249 giây | 10,242 giây |
| p95 quan sát, nearest rank trên 30 mẫu | 20,722 giây | 27,422 giây |

Candidate chậm hơn trung bình **3,296 giây/lượt, khoảng 39,9%**. Chỉ có một lần chạy mỗi câu/mỗi chế độ, nên không khẳng định độ trễ hoặc tỷ lệ chính xác ổn định ngoài tập thử này. Không dùng p95 của 30 mẫu để cam kết SLA.

60 lượt service phát sinh **76 model completions thành công**, tất cả chọn Gemini `gemini-3.5-flash-lite`; gateway log không ghi failed attempt trong đợt này. Số này bao gồm planner/resolver, không đồng nhất với số câu hỏi. Một số response routing/no-context không gọi model sinh câu trả lời. Không có token usage đầy đủ ở service/gateway artifact nên không tính chi phí token hoặc tiền API bằng con số giả định.

## Cách chạy và chấm

- Dùng cùng bộ 30 câu gold v2, câu hỏi được đóng băng trong `cases_frozen.json`; mỗi lượt có history rỗng.
- Gọi trực tiếp service hiện tại trong process riêng của container, qua Neo4j và LLM thật. Không kiểm thử HTTP/frontend trong đợt này.
- Xen kẽ thứ tự baseline/candidate theo từng case để giảm thiên lệch cache/thứ tự. Model/provider settings giữ nguyên, chỉ đổi feature flag trong process đánh giá. Không cố định seed hoặc bảo đảm mọi biến động của provider được loại bỏ.
- Không sửa code/corpus trong lúc chạy. Không sửa .env, bật flag production hoặc restart ứng dụng.
- Codex đọc câu trả lời và nguồn rồi ghi quyết định từng case. Đây **không phải human review độc lập hoặc chứng nhận của chuyên gia HR**. Không gọi thêm LLM judge.
- PASS yêu cầu nội dung chính đủ, đúng điều kiện quan trọng, citation phù hợp và biết dừng khi thiếu bằng chứng. PARTIAL là đúng một phần nhưng thiếu ý/điều kiện; FAIL là không trả lời được yêu cầu hoặc sai chủ đề. API_ERROR tách riêng; đợt này không có exception loại đó.
- Citation IDs đều nằm trong sources/context khi có context trace. Điều đó chỉ kiểm chứng định danh; không tự chứng minh nguồn hỗ trợ mọi phát biểu. Xem nhận xét nội dung trong file chấm.

## Những thay đổi thực tế giữa hai chế độ

| Case | Baseline → Candidate | Quan sát |
|---|---|---|
| 09 — hạn mức vé mùa và xe đạp | PARTIAL → PASS | Candidate giữ thêm điều kiện hoàn thành thử việc, tách đúng một tháng net salary và £2500. |
| 22 — mua thêm phép | FAIL → PASS | Candidate nói rõ chưa có quy tắc khấu trừ mua thêm phép và phân biệt hướng dẫn nghỉ phép chung. Baseline fallback sang ngày trả lương/quy trình duyệt nghỉ. |
| 28 — laptop cho kinh doanh riêng | FAIL → PARTIAL | Candidate không bịa cho phép/cấm và trả lời một phần; baseline fallback hướng dẫn trả laptop khi nghỉ việc. |
| 14 — carryover và bank holidays | PASS → FAIL | Candidate bị gate rồi fallback sang các đoạn về ốm/nghỉ việc/báo trước, mất câu trả lời đúng chủ đề mà baseline có. |
| 27 — quyền Line Manager duyệt khoản vay | PASS → FAIL | Baseline thừa nhận không đủ nguồn xác định thẩm quyền; candidate fallback chỉ trích facts thử việc/khoản vay, không trả lời câu hỏi quyền hạn. |

25/30 case giữ cùng mức đánh giá; có 3 cải thiện và 2 hồi quy về thứ hạng PASS/PARTIAL/FAIL. Số PASS tổng vẫn bằng nhau. Nhiều câu đơn dùng chung helper legacy, nên khác biệt câu chữ/thời gian giữa hai lượt không thể tự quy thành tác động kiến trúc.

## Lỗi còn ảnh hưởng kết quả

1. **Retrieval/alias:** case 03 không tìm được nguồn giờ làm chuẩn, mặc dù Flexible Working ghi 40 giờ; case 05 không lấy đúng Clear Desk/Clear Screen. Case 11 vẫn bỏ nguồn ngân sách học tập ở cả hai chế độ. Đây là lỗi chức năng, không phải API 429/500.
2. **Gate và fallback mất ý:** case 10/29 bị chuyển sang trích đoạn thiếu phần trả lời; candidate 14/27 mất câu trả lời sau gate. Trích nguyên văn không đồng nghĩa đã trả lời đúng câu hỏi. Cần chọn fallback theo requirement và giữ các phần đã có bằng chứng, thay vì chỉ lấy vài facts đầu.
3. **Scope filter áp dụng toàn câu:** case 23 chặn BHXH Việt Nam đúng, nhưng đồng thời bỏ phần phép năm công ty UK có thể trả lời riêng. Cả hai chỉ đạt PARTIAL.
4. **Coverage trace chưa phải semantic score:** topic/facet matching có false negative Việt–Anh. Không lấy `found/unverified/missing_requirements` làm đáp án chuẩn cho bài chấm này.
5. **Trình bày:** đôi khi model đưa `policy_type=historical_company_handbook`, ghi chú “archaical note” hoặc từ ARN không có trong nguồn vào câu trả lời. Chưa làm đổi nội dung quyền lợi chính của các case liên quan, nhưng cần bỏ khỏi bản demo.

Các trường hợp fail trong tập này chủ yếu là bỏ sót/không trả lời đúng phần được hỏi. Không thấy trả lời cho phép vay khi chưa qua thử việc hoặc tự gán Line Manager quyền duyệt vay trong các câu cuối đã chấm. Đây chỉ là quan sát trên tập này, không phải bảo đảm không hallucinate.

## Chưa chứng minh được multi-hop có dependency thực

Candidate có **18 plan decomposed**, 12 lượt legacy/routing và **0 plan có depends_on**. Gold có 6 câu gắn nhãn `multi_hop_dependency`, nhưng nhiều câu chỉ cần một tài liệu hoặc các phần độc lập. Vì vậy, kết quả này đánh giá tốt hơn về **query decomposition/multi-intent**, chưa xác nhận coordinator iterative đã thực hiện được chuỗi phụ thuộc thật.

Không đổi nhãn gold hoặc thêm câu mới giữa đợt để tạo kết quả đẹp. Muốn nghiệm thu iterative reasoning cần một tập nhỏ có chuỗi bằng chứng/phụ thuộc được xác định trước từ nguồn.

## Giới hạn của gold và cách xử lý khi chấm

Validator kiểm tra được file, hash, passage; không chứng minh mọi expected claim được passage hỗ trợ. Tôi giữ gold nguyên trạng và ghi các điểm tranh luận:

- Case 15: Expenses không ghi Xero/receipt như yêu cầu chung trong các passages đã đóng băng. Không ép model bịa quy tắc chứng từ chỉ để khớp gold.
- Case 17/27: People team action post-probation benefits không đủ xác định người duyệt khoản vay. “Không có nguồn xác định” phù hợp hơn kết luận tuyệt đối Line Manager có/không có quyền.
- Case 19: tỷ lệ lương/thưởng trên tuần 5 ngày không phải câu quy định trực tiếp cách tính phép. Chấm việc trả lời pro-rata và mức cơ sở riêng với độ đầy đủ của lời giải thích.
- Case 20: notice lý tưởng 2 tháng không phải deadline phản hồi.
- Case 21: quy trình extend probation không chứng minh nghỉ ốm tự động gia hạn.
- Case 28/30: phạm vi dùng thiết bị và khái niệm employees/payroll không tự chứng minh mọi lệnh cấm/ngoại lệ. Chấp nhận abstention có căn cứ khi nguồn chưa xác định eligibility.

Không so điểm 60% này với con số coverage 35%/45% trước đây: rubric, gold và ý nghĩa metric khác nhau. Đây cũng không phải “dự án hoàn thành 60%”.

## Tính toàn vẹn

Snapshot scoped Neo4j trước/sau có cùng SHA-256:

`00b810df671524ecf2a26ece5dd77fe151c80c82c74fd2fc9bb33da13062f194`

Cả hai có **15.373 nodes, 22.325 relationships**, GraphState revision 17/cùng generation. Các labels/nodes/relationships được chuẩn hóa thứ tự trước khi hash. File hashes của app/corpus/gold/runner không thay đổi. Snapshot nén được lưu để đối chiếu; không có ghi graph trong runner.

## Quyết định sau đợt chạy

**Giữ multi-hop ở chế độ chưa bật mặc định.** Chưa có lợi ích tổng thể đủ rõ để đổi lấy tăng latency và hai hồi quy fallback.

Phạm vi xử lý tiếp theo nên giới hạn ở ba nhóm đã có bằng chứng: fallback theo requirement, alias/retrieval cho case 03/05/11, và scope filter theo từng phần ở case 23. Chưa cần re-index toàn corpus, thiết kế lại ontology hoặc rà lại toàn bộ cạnh. Sau đó chỉ kiểm chứng nhóm lỗi đã sửa và các cặp dễ hồi quy; không tự mở thêm vòng review kiến trúc.

## Hồ sơ bàn giao

- [Tổng hợp số liệu](summary.json).
- [Chấm chi tiết 60 câu, citation và lý do](codex_review_60.json).
- [30 quyết định đối chứng dễ đọc](codex_decisions.json).
- [Câu trả lời và trace gốc](answers.json).
- [Rubric](review_rubric.md).
- `graph_before.json.gz`, `graph_after.json.gz`, `file_hashes_before.json`, `gateway.log`.

