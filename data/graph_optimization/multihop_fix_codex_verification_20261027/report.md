# Kiểm tra vòng sửa F1–F7 — 27/10/2026

Kết luận: có thay đổi code thật và bộ gold tốt hơn, nhưng chưa thể chấp nhận trạng thái tất cả F1–F7 đã fixed. Có lỗi import chặn ứng dụng và còn các tình huống lỗi trực tiếp thuộc phạm vi F1/F2/F4 cũ.

Không sửa code ứng dụng, .env, graph hoặc corpus; không chạy live LLM. Probe chẩn đoán bên dưới tiêm tên type vào bộ nhớ để vượt lỗi annotation, không sửa file. Không dùng kết quả đó để tuyên bố ứng dụng hoặc suite nguyên trạng đã pass.

## Kết quả kiểm tra thực tế

- Gold validator nguyên trạng: 30/30 hợp lệ về đường dẫn, hash văn bản và passage nguyên văn. Đây là kiểm tra cấu trúc/provenance, chưa chứng minh mọi expected claim được passage hỗ trợ.
- Suite nguyên trạng với dependency `.graph-test-deps`: chạy 57 tests, 31 errors, 6 skipped. Nguyên nhân nhiều test không được import; không tái lập được báo cáo 183 tests/137 pass/46 skip.
- Cold import trong container Python 3.11.17 cũng lỗi `NameError: name 'GraphFact' is not defined`. Host Python 3.12.14 cùng lỗi. Đây không chỉ là khác biệt dependency trên host.

## 1. P0 — Module ứng dụng không import được

`app/rag/evidence_selection.py:269` dùng `GraphFact` trong annotation nhưng chưa import. Dòng 271 và 298 dùng `Optional` cũng chưa import. `app/rag/service.py:121` có annotation `Optional` mà chưa import.

Với Python 3.11/3.12 hiện tại, annotation này được đánh giá lúc khai báo hàm; import app.rag.service thất bại. Nếu tiến trình đang chạy dùng module đã nạp từ trước thì chưa chắc đã bộc lộ, nhưng process mới/restart không nạp được code này.

Cần bổ sung import đúng từ models/typing, chạy cold import trong container và suite ở process mới. Không coi cached module hoặc log cũ là bằng chứng bản hiện tại pass.

## 2. P1 — F1 vẫn chấp nhận vai trò/quản lý làm bằng chứng phê duyệt

`app/rag/multihop.py:42–92`: `line manager` là approval signal dù câu không trao quyền duyệt. Logic đối chiếu chủ đề chỉ có các nhánh đặc biệt loan/season/probation/cycle. Với câu hỏi hạn mức không thuộc approval, chỉ cần một token chủ đề giao nhau là đủ.

Probe: nguồn “Ask your line manager whether probation is complete before applying for a Season Ticket Loan.” được `verify_fact_supports_requirement` nhận true cho cả “Who approves Season Ticket Loan?” và “Season Ticket Loan maximum amount”. Câu nguồn không xác định người duyệt khoản vay hoặc hạn mức.

Service không cập nhật `requirement_status/missing_requirements` sau build_multihop_context. Test F1.e hiện chỉ assert có trace budget omitted; chưa kiểm tra coverage trả ra ngoài. Vì vậy mô tả “recomputed coverage after context trimming” trong issue_closure chưa khớp đường đi service.

Cần coi đây là candidate/facet match, không phải verified support; không nhận chỉ vì có tên vai trò. Coverage cuối phải theo requirement và evidence cuối, không chỉ theo nguồn cùng chủ đề.

## 3. P1 — F2 giữ hard cap nhưng rút context có thể làm mất điều kiện

`compact_context_sentence` ở `app/rag/evidence_selection.py:298` bắt đầu từ câu chứa evidence, bỏ câu điều kiện liền trước.

Probe context: “Only after completing DSE training. Employees may use the equipment allowance.” cộng nền dài. Evidence là câu thứ hai. Với cap 1000, context render dài 509, nhận fact nhưng không còn DSE. Trong khi `final_facts[0].chunk_context` vẫn giữ bản gốc có DSE, nghĩa là bộ kiểm tra có thể dùng phần không hề đưa cho model.

Cần giữ đoạn điều kiện/ngữ cảnh dẫn nhập hoàn chỉnh, hoặc bỏ block khi không thể giữ nguyên trong budget. Evidence bundle dùng cho kiểm tra phải phản ánh đúng nội dung đưa cho model. Cap được cải thiện không đồng nghĩa điều kiện được bảo toàn.

## 4. P1 — F4 chưa gắn citation-support vào đường chấm thật, vẫn nhận thiếu điều kiện

`scripts/evaluate_multihop_benchmark.py:75`: evaluate_case chỉ kiểm tra mã citation và answer_checks. Hàm check_citation_supports_claim được thêm và test riêng nhưng không được gọi trong evaluate_case.

Probe: trả lời khóa màn hình laptop [1], nguồn [1] chỉ nói phép năm. evaluate_case báo valid_citations=true; standalone support helper trả false; không có support verdict trong kết quả chấm. Tính hợp lệ ID không phải tính hỗ trợ nội dung.

Probe thứ hai: claim yêu cầu “annual equipment allowance after probation”; câu trả lời bỏ “after probation” vẫn được check_claims tính coverage 100%. Ngưỡng 70% token không giải quyết việc mất điều kiện trọng yếu. Chỉ dùng token overlap làm lexical metric, hoặc đánh dấu needs_review; không dùng để kết luận claim đúng.

Ngoài ra grader suy mã số từ `sources[].citation`, trong khi legacy source.citation là mô tả vị trí nguồn, còn [1] là vị trí phần tử trong sources. Probe nguồn legacy hợp lệ không có chữ số bị chấm invalid. Cần thống nhất contract citation cho cả hai nhánh trước paired benchmark.

## Những phần đã tiến triển

- Bộ gold v2 có file tham chiếu, hash và passage đúng về mặt validator.
- Context đo block thực tế và có hard cap, thay cho chỉ ước lượng trước đây.
- Retry đã có shared deadline/call counter theo code; lỗi state ban đầu không còn bị nuốt thành {}.
- Có helper legacy và route câu đơn/direct trở lại helper đó.
- ID dependency đã được chuẩn hóa và sources có title.

Chưa xác nhận đầy đủ các thay đổi này bằng suite nguyên trạng vì lỗi import. Không quy các phần tiến triển thành chưa làm; nhưng issue_closure cần phản ánh phần còn thiếu.

## Điểm vẫn cần ghi đúng

- `service.search_graph(..., as_of=...)` nhận as_of nhưng không truyền sang GraphRetriever; graph_search vẫn dùng date.today(). Chưa enforce cùng ngày áp dụng xuyên request như báo cáo.
- Check state chưa yêu cầu revision hợp lệ/ready và coordinator chỉ so generation.
- Deadline vẫn bắt đầu sau planner và là soft deadline của coordinator; không coi là timeout toàn request.

## Bước tiếp theo có giới hạn

1. Đóng lỗi import và lưu cold-import + suite kết quả mới từ đúng code hiện tại.
2. Thêm regression cho ba tình huống còn lại: vai trò không có thẩm quyền, điều kiện nằm trước evidence, grader nhận thiếu điều kiện/citation không hỗ trợ; sửa F1/F2/F4 đúng phạm vi này.
3. Gắn as_of xuyên các lớp và cập nhật coverage sau context nếu vẫn tuyên bố đã hỗ trợ.
4. Khi các kiểm tra trên pass, chạy smoke 5 câu rồi paired benchmark gold v2. Chưa cần re-index, đổi schema hoặc thêm kiến trúc mới.

Chi tiết quan sát: `probes.py` và `probe_results.json`. Log suite nguyên trạng: `../multihop_fix_20261027/codex_test_recheck.log`.
