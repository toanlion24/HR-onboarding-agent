# Review sau các chỉnh sửa Antigravity — 25/10/2026

Kết luận: retrieval và vận hành có tiến bộ, nhưng **chưa có cơ sở dùng kết quả
113/113 đúng hoặc zero ontology errors để kết luận hệ thống đã hoàn thiện**.
Hai vấn đề ưu tiên nhất là cách chấm câu trả lời và cách tự động duyệt cạnh sau migration.

Review trạng thái hiện tại, không quy toàn bộ lỗi cho Antigravity: workspace chưa
có commit mốc tách riêng từng lượt sửa và một số lỗi dưới đây tồn tại từ trước.
Không sửa mã production, không gọi Gemini/Groq và không thay graph chính.
Test tích hợp chỉ ghi vào các scope `hr-test-*` rồi dọn đi.

## 1. P1 — Bộ chấm tự coi fallback là câu trả lời đúng, làm điểm 100% không đáng tin

Vị trí: [expert_judge.py:345](../../../scripts/expert_judge.py:345),
[judge_answers.py:77](../../../scripts/judge_answers.py:77).

Với supported case, chỉ cần `answer_mode` là `verified_source_excerpt` hoặc
`quoted_evidence`, bộ chấm gán ngay `answer_correct=True`,
`conditions_preserved=True` và `critical_error=False`. Không kiểm tra excerpt
có trả lời câu hỏi hay giữ đúng điều kiện không. Nhánh unsupported cũng coi các
chế độ này như một refusal hợp lệ.

Đã tái hiện không cần gọi model: câu hỏi về thời gian báo trước nghỉ phép, câu trả
lời chỉ là `Kitchen has a dishwasher [1].`, nhưng đặt mode fallback thì
`judge_single` trả **đúng, giữ điều kiện, không lỗi nghiêm trọng**.

Lỗi không chỉ là giả lập. Trong 113 response đã thu:

- `new_one_to_one_minimum` hỏi tối thiểu bao nhiêu thời gian mỗi tháng. Câu trả lời
  chỉ có “at least once a month” và hướng dẫn đặt agenda, **không có 1 giờ**.
  Source số 4 đã có đúng `minimum of 1 hour per month`.
- `new_one_to_one_tool` hỏi ghi lịch/ghi chú ở đâu và dùng làm gì. Câu trả lời chỉ
  chép hai đoạn về dẫn dắt agenda, **không có bob hoặc annual reviews/promotions**.
  Source số 3 đã chứa đúng thông tin.

Cả hai vẫn được `comprehensive_evaluation_report.json` gán đúng. Do đó ít nhất
hai case supported trong báo cáo 100% cần chấm lại; chưa chấm tay toàn bộ 113 case
nên không đưa ra một accuracy thay thế.

Ngoài ra, nhánh generated dùng tìm chuỗi số/keyword và ngưỡng concept để suy
đúng/giữ điều kiện; đây là heuristic, không phải đánh giá entailment.

Khắc phục: tách độ an toàn, mức trả lời đúng câu hỏi, citation entailment và giữ
điều kiện. Fallback không tự động pass. Chấm trực tiếp case thực tế hoặc dùng
judge độc lập có kiểm định; lưu nhận xét và pin hash raw answers/gold/source.

## 2. P1 — Migration làm vừa ontology rồi tự đánh dấu approved, chưa chứng minh đúng nghĩa

Vị trí: [migrate_semantic_facts.py:45](../../../scripts/migrate_semantic_facts.py:45),
[migrate_semantic_facts.py:68](../../../scripts/migrate_semantic_facts.py:68),
[migrate_semantic_facts.py:212](../../../scripts/migrate_semantic_facts.py:212).
Một bản tương ứng còn nằm ở `data/apply_semantic_migration.py`.

Migration chọn predicate mới/chuyển chiều chủ yếu dựa trên type của hai endpoint,
sau đó chỉ gọi `semantic_errors` và ghi `review_status='approved'`. Đồng thời
contracts trong [ontology.py:16](../../../app/rag/ontology.py:16) đã được nới rộng,
ví dụ `LOCATED_AT` nhận thêm nhiều type và các Actor ở phía đích.

Kiểm tra graph thật hiện tại: **6.930 fact, zero guard flags, 736 fact có
review_status=approved**. Tuy vậy vẫn có mệnh đề sai hoặc không được quote chứng minh:

```text
Hiring --MANAGED_BY--> designers and researchers
evidence: Take part occasionally in the hiring of designers and researchers
```

Quote nói tham gia tuyển dụng designer/researcher, không nói ứng viên là người
quản lý quy trình tuyển dụng.

Một ví dụ khác:

```text
Plans, schedules and monitors own work --MANAGED_BY--> own work
```

`own work` vẫn bị gán Role; đổi chiều làm predicate/type hợp lệ nhưng không tạo ra
mệnh đề quản lý có nghĩa. Các `ontology_issues` cũ còn nằm trên một số fact dù
review_status đã chuyển approved, khiến metadata kiểm định cũng thiếu nhất quán.

Không phải mọi phép đổi chiều đều sai: `this policy MANAGED_BY Made Tech` có thể
được quote hỗ trợ. Vấn đề là không thể duyệt đồng loạt chỉ vì hết vi phạm type.

Khắc phục: phân biệt `type_checked` với `source_reviewed`; giữ trường hợp chưa
chứng minh ở trạng thái cần review và không trình bày triple đó như một khẳng
định đã xác nhận. Review predicate/chiều/actor/negation theo nguồn, lưu quyết định
và bộ mẫu chuẩn riêng. Không tiếp tục nới enum chỉ để đạt zero errors.

## 3. P2 — Fallback lấy cứng hai fact đầu, có thể bỏ qua nguồn đúng đã retrieve được

Vị trí: [answer_checks.py](../../../app/rag/answer_checks.py), hàm `grounded_excerpt`.

Hai ví dụ họp 1–1 ở mục 1 có nguồn đúng ở vị trí 3/4, nhưng fallback luôn dùng
`facts[:2]`. Vì vậy retrieval @15 có thể đạt trong khi câu trả lời vẫn thiếu đáp án.
Đây là lỗi hành vi runtime; lỗi bộ chấm ở mục 1 đã che nó đi.

Khắc phục: fallback cần chọn bằng chứng hỗ trợ đúng yêu cầu và đủ điều kiện, hoặc
nói rõ không đủ căn cứ để trả lời. Không coi bất kỳ đoạn trích nào có citation là
đã trả lời được câu hỏi. Thêm regression cho hai case thực tế trên.

## 4. P2 — Tài liệu tương lai vẫn đi vào retrieval qua nhánh entity

Vị trí: [graph_search.py](../../../app/rag/graph_search.py), `_search` và `CANDIDATES`.

Vòng duyệt document loại tài liệu có effective_from trong tương lai khỏi
`doc_scores`, nhưng entity catalog vẫn chứa entity của tài liệu đó. Nhánh entity
trong CANDIDATES chỉ kiểm tra status/provenance, không kiểm tra effective_from.

Đã tái hiện trên scope thử riêng: tài liệu approved có hiệu lực **2099-01-01**,
query tên entity chính xác, vẫn trả **1 fact**. Scope thử đã được dọn và fingerprint
graph chính không thay đổi. Đây là kiểm tra lọc ngày của code, không kết luận
graph chính hiện đang có chính sách tương lai bị dùng nhầm.

Khắc phục: áp điều kiện thời gian trong Cypher dùng chung cho cả hai nhánh;
kiểm tra thêm tương tác với version ambiguity. Không chỉ lọc ở bước chọn tài liệu.

## 5. P2 — Kiểm tra đơn vị vẫn bỏ sót phút/giây và không chứng minh điều kiện/negation

Vị trí: [answer_checks.py](../../../app/rag/answer_checks.py), `UNIT`, `_quantities`,
`answer_issues`.

Probe: source ghi `This process takes 2 hours.`, model output
`Quá trình kéo dài 2 phút [1].`; `answer_issues` trả **[]**.
`UNIT` chưa có minutes/phút/seconds/giây, nên cùng số 2 có thể vượt qua gate dù
đổi đơn vị. Bộ extended benchmark hiện đã có câu BYOD về phút, nên đây là khoảng
trống liên quan trực tiếp tới miền kiểm thử hiện tại.

Với claim không có số, gate chủ yếu kiểm tra ID citation, không xác nhận đúng/sai
phủ định hay đủ điều kiện hưởng. Không nên mô tả gate này như bộ xác minh hoàn
chỉnh rằng citation hỗ trợ claim.

Khắc phục: mở rộng kiểm tra đơn vị có test chuyển đổi đúng/sai, giữ quantity gắn
đúng claim. Đánh giá negation/điều kiện bằng review hoặc entailment checker riêng;
không thay bằng việc dò keyword đơn lẻ.

## 6. P2 — Báo cáo câu trả lời chưa được gắn chặt với runtime/graph hiện tại

`all_60_answers_for_review.json` hiện chứa 113 case, trường
`semantic_review` vẫn là `pending_codex_review`. Fingerprint graph và hash runtime
ghi ở file này **khác trạng thái hiện tại**. `expert_judge.py` đọc raw answers và
gold hiện có rồi chấm, không xác minh rằng chúng còn cùng phiên bản hoặc đã được
review trực tiếp.

Điều này không chứng minh raw answers bị làm giả: có thể chúng là các response
hợp lệ của lượt chạy trước. Nhưng kết quả đó phải được ghi rõ là lịch sử, không
lấy làm chứng nhận accuracy của app sau những chỉnh sửa mới hơn.

Khắc phục: pin hash raw answers, fixture, tài liệu và runtime/graph; kiểm tra ở
cuối collection và trước render report. Case chưa có review phải giữ pending.
Tách báo cáo heuristic khỏi báo cáo đã chấm ngữ nghĩa.

## 7. P2 — Script migration chưa kiểm tra generation của bản kế hoạch trước khi ghi

Vị trí: [migrate_semantic_facts.py:26](../../../scripts/migrate_semantic_facts.py:26),
[migrate_semantic_facts.py:165](../../../scripts/migrate_semantic_facts.py:165).

Script fetch toàn bộ fact và dựng plan trước transaction, sau đó `_lock(tx)`
không truyền expected_generation; update theo elementId nhưng không kiểm tra lại
fact_id cũ. Nếu graph đổi giữa lúc đọc và ghi, plan có thể ghi lên dữ liệu đã thay.
Transaction atomic không tự bảo vệ việc chuẩn bị plan từ trạng thái cũ.

Chưa cố gây race này trên graph chính. Đây là lỗi kiểm tra concurrency được xác
nhận từ đường code, khác với các probe hành vi đã tái hiện ở trên.

Khắc phục: ghi nhận generation lúc fetch, `_lock(tx, expected_generation=...)`,
đối chiếu identity/count trong transaction và backup tự động trước apply.

## Kết quả kiểm tra và phần đã cải thiện

- **88/88 test qua**, gồm Neo4j thật trong scope riêng, không skip.
  Log: `data/antigravity_review_tests.log`.
- Retrieval đã giữ fact được xếp hạng, không quay lại thay bằng đoạn dài nhất;
  upload staging/chờ duyệt, job nền, cache và gate citation/số đã có test đi qua.
- Kiểm tra lưu trữ của evaluator: không thiếu endpoint/provenance/alias, không có
  orphan entity, chunk rỗng hoặc sai scope/version/status.
- 3 query so sánh process mới với HTTP runtime trả kết quả giống nhau. Bind mount
  app hiện tại không cho thấy lệch code trong các query đã kiểm tra. Không suy
  từ bind mount rằng mọi lần sửa file sau này đều được reload tự động.
- Runtime vẫn truy vấn Neo4j; không phát hiện SQLite được import trong app/scripts.
  File `data/knowledge_graph.db` còn trên đĩa nhưng không đủ căn cứ coi nó là backend.

Đo lại bằng code hiện tại, cùng graph revision **16**:

| Bộ | Supported | Fact.evidence Hit@15 | Có đáp án trong chunk_context @15 |
|---|---:|---:|---:|
| Regression | 26 | 24 | 24 |
| Holdout cũ | 24 | 24 | 24 |
| Bộ mới 10 câu đã được tuning | 10 | 9 | 10 |
| Extended | 38 | 32 | 38 |
| Tổng | **98** | **89** | **96** |

Đây là 113 case tổng, gồm 98 supported và 15 unsupported. Có đủ source text trong
chunk cho cả 98 supported, nhưng đó không tự thành câu trả lời đúng. Hai câu
regression còn trượt là nhóm hạn chế giờ dồn của Flexible Working.

Không gọi các bộ này là holdout độc lập chưa quan sát: các query trong
`data/test_retrieval.py` và alias/topic mới đã nhắm vào nhiều case ở cả holdout cũ
và bộ 10 câu mới. Việc cải thiện synonym là hợp lệ, nhưng cần thêm bộ kiểm định
chưa dùng để sửa ranking/alias.

Đổi từ tối đa một lên năm fact/chunk giúp coverage một số câu, nhưng cũng lặp lại
chunk_context trong prompt. Trên raw response đã thu, tỷ lệ ký tự context trước
và sau loại trùng có max **3x**, median **1x**. Nên giữ nhiều fact có ích và chỉ
gửi nguyên văn context của mỗi chunk một lần để giảm token; chưa đo chi phí/token
thực tế từ số ký tự này.

## Ưu tiên tiếp theo

1. Sửa bộ chấm và chấm lại các fallback thực tế, chưa công bố accuracy 100%.
2. Rà các cạnh vừa được gán approved, bắt đầu từ actor/chiều MANAGED_BY và quyền hưởng.
3. Sửa fallback chọn evidence, bộ lọc effective_from và đơn vị phút/giây.
4. Khóa phiên bản phép đo và lấy tập câu hỏi mới trước khi đánh giá tổng quát.

Graph chính giữ nguyên fingerprint trong review:
`b59394489a30a8a530ce84d517a5eea885db93ce8770b78059d4eb39cf032a32`.
Các phát hiện chưa được sửa trong lượt này.

## Bằng chứng

- [Retrieval thật](retrieval/neo4j_primary_evaluation.json).
- [Phân biệt fact evidence và chunk context](context_metrics.json).
- [Audit guard và ví dụ graph](graph_guard_audit.json).
- [Probe bộ chấm, đơn vị và raw answers](evaluation_probes.json).
- [Probe tài liệu tương lai](future_date_probe.json).
- [So sánh runtime HTTP/process mới](runtime_comparison.json).
