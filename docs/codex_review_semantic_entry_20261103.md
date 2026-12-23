# Review Semantic Graph Entry — 03/11/2026

## Kết luận

Hướng kiến trúc phù hợp: dùng embedding để tìm điểm vào, sau đó lấy bằng chứng từ Neo4j. Tuy nhiên, bản hiện tại **chưa đủ điều kiện bật mặc định**. Các lỗi dưới đây nằm ở search và đánh giá; không có bằng chứng cần xây lại graph để giải quyết chúng.

Review đọc code, đối chiếu corpus/artifact và chạy probe độc lập bằng mock. Không sửa production, graph, corpus hay `.env`; không chạy lại bộ thu câu trả lời qua provider. Neo4j localhost:7688 không kết nối được trong lượt kiểm tra này, nên không xác nhận lại integration sống.

## 1. [P1] Entity semantic hit vẫn bị chặn bởi lexical overlap

Vị trí: `app/rag/graph_search.py:330–340,430–438`.

Entity candidate chỉ được đưa vào `scores`. Khi duyệt Fact, `sem_score` lại chỉ lấy từ `semantic_fact_scores`, tức kênh Fact. Vì vậy, Fact nối với Entity tìm đúng bằng embedding vẫn bị `if not overlap and sem_score <= 0.0: continue` loại nếu không trùng từ khóa.

Probe: candidate Entity hợp lệ score 0.9, có Fact được truy vấn về; câu hỏi không trùng từ tiếng Anh của evidence → **0 kết quả**. Đây chính là tình huống cross-lingual mà kênh Entity cần giải quyết.

Sửa: giữ provenance semantic seed → hydrated Fact và mức hỗ trợ riêng; cho Entity semantic hợp lệ vượt lexical gate, sau đó áp dụng guard chính sách/ambiguity và ranking thống nhất. Test phải đi qua `_search`, không chỉ gọi candidate lookup.

## 2. [P1] Direct Fact hydration bỏ qua nguồn có nhiều phiên bản

Vị trí: `app/rag/graph_search.py:350–357,381–403`.

Nhánh semantic truyền `ambiguous=[]` trước khi tính danh sách tài liệu có nhiều phiên bản. Nhánh lexical truyền danh sách đúng, nhưng các `semantic_fact_rows` sau đó được gộp trở lại mà không kiểm tra lại.

Probe: hai Document cùng source, status approved, version 1 và 2; semantic Fact vẫn được trả về với hydration `ambiguous=[]`.

Sửa: tính eligibility và ambiguity trước mọi hydration, dùng chung cho cả hai kênh. Thêm integration fixture có hai phiên bản và kiểm tra kết quả thực tế.

## 3. [P1] Bộ gold có đáp án không được nguồn xác nhận; metric chưa chấm quan hệ

Vị trí: `scripts/build_benchmark_dataset.py:54–55,90–91,116–117`; `scripts/benchmark_semantic_graph_entry.py:48–64,139–142`.

Ví dụ đối chiếu nguồn hiện tại:

- `en_03` kỳ vọng `10 months` cho Season Ticket Loan; tài liệu chỉ nói khấu trừ mỗi tháng, không quy định 10 tháng.
- `vi_12` kỳ vọng `2 weeks notice` cho nghỉ từ một tuần trở lên; nguồn quy định nghỉ 1–2 tuần phải báo trước 4 tuần, hơn 2 tuần phải báo trước 3 tháng.
- `vi_29` hỏi chuyển phép sang năm sau nhưng được gán gold dương trong Taking Holiday, trong khi nguồn không xác nhận chính sách carry-over.
- Nhiều case kỳ vọng `save up to 42%`; nguồn Cycle to Work hiện ghi 25%–39%.

Evidence checker còn bỏ các token ngắn, ghép toàn bộ Fact/context rồi tìm từng từ rời. Probe: hai Fact “A chair is blue.” và “A desk is red.” vẫn đạt recall **1.0** cho `blue desk`. Metric precision thực tế chỉ kiểm tra đúng file, không kiểm tra Fact có trả lời đúng ý hay không.

Hệ quả: các con số evidence recall/precision hiện tại không đủ chứng minh chất lượng hay mức cải thiện. Sửa bằng evidence group gắn quote/Fact/Chunk và điều kiện cụ thể; unsupported có gold abstention riêng. Giữ bộ cũ để truy vết, version/hash bộ sửa và chạy lại A/B/C.

## 4. [P1] Báo cáo nghiệm thu bỏ sót tiêu chí câu ngoài phạm vi đang xấu đi

Vị trí: `data/artifacts_semantic_graph_entry_20261103/entry_results_A_B_C.json`; `issue_closure.md:30–38`.

Theo metric của chính benchmark, số câu OOD trả về ít nhất một Fact:

- A: **13/15 (86.67%)**.
- B và C: **14/15 (93.33%)**.

Đây là false retrieval, không đồng nghĩa model đã trả lời sai; nhưng gate “unknown false acceptance không tăng” của kế hoạch đang không đạt. Không thể chỉ dựa vào Hit@3 tăng để đánh dấu hoàn thành mọi tiêu chí. Context evidence recall C cũng chỉ **55% theo bộ chấm hiện tại**, chưa phải đủ bằng chứng mọi ý.

Sửa: công bố riêng false retrieval, false answer và abstention; áp dụng đầy đủ gate gốc. Không đổi ngưỡng để hợp thức hóa kết quả.

## 5. [P2] Có phát hiện ambiguity nhưng runtime không xử lý

Vị trí: `app/rag/semantic_linking.py:182–196`; `app/rag/graph_search.py:301,328`.

Candidate lookup đặt `is_ambiguous=True` nhưng vẫn trả candidates; `_search` gán `semantic_trace` rồi không dùng nó. Probe với cờ ambiguity true vẫn trả Fact. Đặc biệt còn so source path của Fact với title của Entity nên danh tính policy chưa đồng nhất.

Sửa: dùng Document identity thống nhất; ambiguity cần dẫn tới clarification hoặc tiếp tục tìm bằng chứng phân biệt có ngân sách. Đừng loại mọi cặp điểm gần nhau vì câu nhiều ý có thể hợp lệ. Test phải kiểm tra hành vi cuối, không chỉ assert cờ trong trace.

## 6. [P2] Không kiểm tra tương thích encoder với index khi truy vấn

Vị trí: `app/rag/semantic_index.py:248–281`; `app/rag/semantic_linking.py:95–126`.

Index load chỉ so generation, không so model/revision/prefix/text builder với query backend. Probe thay model name/revision vẫn chạy vector search. Nếu model mới cùng dimension, cosine giữa hai không gian khác nhau không có ý nghĩa mà không phát sinh lỗi shape. Active cache cũng không đọc lại current pointer nếu generation giữ nguyên, nên process khác publish index mới có thể chưa được dùng.

Sửa: xác minh encoder/index contract trước encode/search; reload theo build pointer, kiểm tra scope/revision và record bindings. Mismatch phải fallback lexical có trace. Test cache key khác nhau hiện tại chưa kiểm tra runtime compatibility.

## 7. [P2] `--scope` của builder không thực sự điều khiển nguồn export

Vị trí: `scripts/build_semantic_graph_index.py:136–183,382–384`; `app/rag/neo4j_store.py:119–120`.

Builder nhận scope argument nhưng gọi `Neo4jStore.query` không truyền nó. Wrapper luôn dùng `settings.neo4j_scope`. Do đó `--scope OTHER` có thể đọc graph scope mặc định rồi ghi record/manifest dưới OTHER. Probe xác nhận không có export query nào nhận scope argument.

Sửa: query/read nhận scope rõ ràng xuyên suốt export và kiểm tra state; không ghi nhãn scope theo argument khi dữ liệu đọc từ scope khác. `source_snapshot_digest` hiện chỉ hash source/title, cũng cần đổi thành digest payload nguồn thực sự được index.

## 8. [P2] Test và báo cáo câu trả lời chưa xác minh những gì đang tuyên bố

Vị trí: `tests/test_semantic_graph_entry.py:294–300,433–437,487–490`; `scripts/run_answer_eval_ab.py:77,97,154–164`.

- Các test filter chủ yếu kiểm tra chuỗi Cypher có substring; bốn integration test được viện dẫn thuộc BFS, không thực thi semantic hydration.
- Test `test_20_plain_abstention_preserved` gọi Neo4j thật, hardcode localhost:7688 và không phục hồi URI; không phải unit test độc lập, cũng không kiểm tra câu trả lời abstention.
- Collector lấy `resp.get('citations', [])` nhưng service trả `sources`. Vì vậy artifact hiện mất map citation/source; không thể nghiệm thu citation từ trường rỗng này.
- “Both Answered” được gán theo việc thiếu hai chuỗi abstention; không phải verdict nội dung đúng. Artifact `vi_02` trả lời chung về chương trình vay, không trả mức trần, vẫn được đánh dấu Both Answered.
- Có ba lượt gọi lỗi 429 trong báo cáo; không được tính là hoàn thành chấm chất lượng 30 câu trả lời.

Sửa: tách unit/live opt-in, test semantic query trên scope fixture, lưu đầy đủ sources/context/Fact IDs/checks/model/API error. Chấm nội dung, điều kiện, con số, citation bằng quyết định có binding; API error để riêng.

## Kiểm chứng của Codex

- Probe script: `scratch/review_semantic_entry_20261103.py`.
- Kết quả: `data/semantic_entry_codex_review_20261103_probes.json`.
- Nhóm test semantic + search contract + review fixes: **53 passed, 1 failed, 3 skipped**; lỗi là unit test phụ thuộc Neo4j localhost không kết nối được.
- Chạy pytest từ root bị **5 lỗi collection**: tự thu cả script ở scratch/data, gọi kết nối ngoài ngay khi import và trùng tên module test với snapshot lịch sử. Xem `data/semantic_entry_codex_review_20261103_tests.log`. Cần cấu hình testpaths về `tests` và bảo vệ executable script bằng main guard; không xóa snapshot để né lỗi.
- Chạy riêng thư mục `tests`: **219 passed, 1 failed, 50 skipped**, 29 subtests passed trong 57.89 giây. Lỗi duy nhất là test semantic số 20 gọi Neo4j thật khi localhost:7688 không kết nối được. Đây là vấn đề cách tổ chức test, không phải bằng chứng thuật toán search sai. Log: `data/semantic_entry_codex_review_20261103_tests_scoped.log`.
- Hash graph trong artifact Anti trước/sau giống nhau; đây là bằng chứng lịch sử, không thay cho kiểm tra Neo4j sống trong lượt này.

## Thứ tự xử lý và điểm dừng

1. Sửa Entity semantic gate và dùng chung filter/version cho cả hai kênh; regression test cho đúng hai lỗi này.
2. Sửa gold, evidence metrics, citation collector và gate OOD; chạy lại retrieval A/B/C trên bản gold đã đóng băng. Chưa cần gọi LLM ở bước này.
3. Hoàn thiện ambiguity, encoder compatibility và scope export trong cùng đợt kỹ thuật.
4. Khi retrieval qua gate, chỉ thu lại các lượt API lỗi và case bị ảnh hưởng để chấm nội dung; nếu cần kết luận một phiên bản thống nhất thì chạy cohort cố định trên đúng phiên bản đó.

Không đề xuất thêm cạnh, sửa dữ liệu graph hoặc bật BFS chỉ để chữa các lỗi search này. Bật semantic mặc định sau khi các gate đã qua; không yêu cầu hệ thống đạt tuyệt đối trên mọi câu hỏi.
