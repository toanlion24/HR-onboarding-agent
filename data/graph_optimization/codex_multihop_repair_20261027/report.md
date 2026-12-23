# Kết quả sửa trực tiếp multi-hop — 27/10/2026

Đã sửa lỗi import và các tình huống còn lại thuộc F1/F2/F4 đã tái hiện trong vòng xác minh trước. Không sửa Neo4j, nội dung corpus, .env, hoặc bật/deploy tính năng. Chưa chạy lại live LLM benchmark.

## Thay đổi

- Bổ sung import GraphFact/Optional để module hoạt động trong process mới.
- Bộ lọc requirement không còn coi tên vai trò hoặc relation trích xuất đơn lẻ là bằng chứng thẩm quyền. Tìm tín hiệu phê duyệt trong nguyên văn nguồn và cùng câu/chủ đề được hỏi. Câu hỏi hạn mức/thời lượng cần có tín hiệu tương ứng; fact điều kiện thử việc không còn đủ cho hạn mức.
- Ghi rõ topic/facet filter chỉ chọn ứng viên, không phải semantic entailment. Không truyền clue từ dependency thiếu evidence; cập nhật coverage/missing requirements sau khi chốt context cuối cùng, kể cả dependency bị mất vì budget.
- Ngừng rút context theo câu đơn có thể mất điều kiện đứng trước. Giữ toàn bộ chunk context hoặc bỏ block nếu quá ngân sách. Vì vậy các chunk quá dài có thể khiến hệ thống trả lời ít hơn; trace ghi nhận nguồn bị bỏ, thay vì bỏ điều kiện rồi đưa ra câu trả lời thiếu căn cứ.
- Giữ hard cap và làm rỗng registry nếu không còn block nào sau trimming.
- Grader dùng citation registry rõ ràng hoặc vị trí nguồn cho nhánh legacy, không suy citation ID từ số phiên bản/năm trong mô tả nguồn.
- Gắn kiểm tra lexical của nguồn được cite vào evaluate_case, tách ID hợp lệ với support verdict. Lexical match không được coi là semantic verified; output ghi needs_review.
- Không tính claim được cover khi chỉ đạt 70% token và mất điều kiện. Giữ metric tương thích nhưng ghi rõ lexical_coverage_not_correctness và semantic_verdict=needs_review. Đây không thay thế chấm nội dung/người chấm.
- Truyền as_of qua service → retriever → GraphSearch, dùng cùng ngày cho bộ lọc catalog và Cypher, kể cả retry tìm kiếm nội bộ.
- Chọn chữ ký search callable trước khi gọi; không bắt TypeError bên trong search rồi thực hiện lại query ngoài bộ đếm.

## Kiểm chứng thực sự chạy

| Kiểm tra | Kết quả |
|---|---|
| 7 tests tái hiện đầu tiên sau sửa import, trước sửa logic | 6 failures + 1 error, đúng các lỗi cần sửa |
| Nhóm multi-hop cuối cùng | 48/48 pass |
| Toàn suite cuối cùng | 194 tests; 148 pass, 46 skip, 0 fail/error; 27,522 giây |
| Cold import host Python | IMPORT_OK |
| Cold import container Python 3.11 | IMPORT_OK |
| Gold v2 validator | 30/30 hợp lệ về file, hash văn bản, passage nguyên văn |

11 regression tests mới ở `tests/test_multihop_final_regressions.py`: vai trò không có thẩm quyền, điều kiện không phải hạn mức, điều kiện dẫn nhập, claim thiếu điều kiện, support trong luồng chấm thật, citation legacy, truyền as_of, coverage sau context, dependency thiếu nguồn, bộ lọc lịch sử ngày áp dụng và TypeError không được làm lặp search.

Hai fixture cũ được chỉnh có lý do:

- Test normalization dependency: evidence thêm tên chính sách được hỏi để test ID normalization không dựa vào fact lạc chủ đề.
- Test renumber citation: budget 300→400 ký tự để block nhỏ thực sự vừa đầy đủ header/context; bổ sung assert output không vượt 400. Chunk lớn vẫn phải bị loại. Không sửa gold theo output model.

## Phạm vi kết luận

Đã kiểm chứng lỗi code/tình huống regression trên. 46 tests yêu cầu môi trường tích hợp vẫn skip, không tính là đã pass. Cold import container không phải triển khai/restart ứng dụng.

Không khẳng định chất lượng trả lời đã tăng: chưa chạy smoke hoặc paired benchmark qua LLM. Bộ lọc candidate, lexical coverage và citation-support screen đều không chứng minh entailment. Deadline hiện vẫn là soft deadline của coordinator, không phải hard cancellation toàn request. Bộ gold validator xác nhận provenance/cấu trúc, không thay thế rà nội dung từng expected claim.

Bước kế tiếp có giới hạn: chạy smoke 5 câu với gold v2, sau đó paired benchmark nếu API ổn định; chấm người các câu về điều kiện, con số, thẩm quyền và thiếu nguồn. Không cần dựng lại graph hoặc đổi schema.

## Bằng chứng

- `verification.json`: exit code, số tests, hash file sau sửa.
- `full_suite.log`: log suite đầy đủ.
- `cold_import_host.log`, `cold_import_container.log`: cold import.
- `gold_validator.log`: kiểm tra bộ gold v2.

Các báo cáo review cũ được giữ để thể hiện trạng thái trước sửa.
