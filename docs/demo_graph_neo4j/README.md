# Demo sử dụng Document, Chunk, Entity và Fact trên Neo4j

Thời lượng gợi ý: 8–10 phút. Dùng một tài liệu Season Ticket Loan làm ví dụ xuyên suốt, thay vì vẽ toàn bộ hơn 15.000 node.

Các truy vấn đều đã chạy thành công ở chế độ read-only. Không gọi LLM, không ingest, không sửa dữ liệu. Revision/generation trước và sau giống nhau; xem `verified_results.json`. Kết quả là ảnh chụp lúc kiểm tra, không bảo đảm dữ liệu sẽ mãi giữ nguyên sau các lần ingest khác.

## Chuẩn bị

1. Mở Neo4j Browser: **http://localhost:7475/browser/**.
2. Nếu cần nhập địa chỉ kết nối Bolt từ Windows, dùng `bolt://localhost:7688`. Đăng nhập bằng thông tin Neo4j đang dùng trong .env; không đưa mật khẩu lên slide.
3. Mở [demo.cypher](demo.cypher). Đây là nguồn câu lệnh chính thức của demo; chạy từng query riêng.
4. Chạy ba lệnh tham số dưới đây, **mỗi lệnh một lần Run**:

```text
:param scope => "hr-onboarding-agent"
```

```text
:param source => "benefits/season_ticket_loan.md"
```

```text
:param as_of => "2026-10-27"
```

Ngày trên là ngày áp dụng của buổi demo đã kiểm tra. Nếu muốn xem theo ngày khác, đặt lại as_of. Scope tách dữ liệu dự án này với dữ liệu khác trong cùng database.

## Bước 1 — Giới thiệu quy mô, không vẽ toàn bộ graph

Chạy `01_counts`, chọn **Table**.

Kết quả lúc kiểm tra: Document 173, Chunk 1532, Entity 6736, Fact 6931, GraphState 1, tổng 15373 node.

Tiếp theo chạy `02_relationships`, chọn Table:

- Đây là các cạnh vật lý CONTAINS, SUPPORTS, SUBJECT_OF, OBJECT.
- Tổng là 22325 cạnh trong snapshot kiểm tra.
- Không nhầm 6931 Fact nodes với 22325 cạnh vật lý.

Lời trình bày: “Đây là quy mô lưu trữ. Em sẽ chọn một chính sách để minh họa cấu trúc và truy vết, vì số lượng node không tự phản ánh độ chính xác.”

## Bước 2 — Document trả lời câu hỏi “Thông tin đến từ đâu?”

Chạy `03_document`, chọn Table.

Xem source, title, version, status, country và language của tài liệu Season Ticket Loan.

Lời trình bày: “Document đại diện tài liệu gốc. Metadata cho biết phiên bản, trạng thái và phạm vi của nguồn; chatbot không mặc định áp dụng chính sách của nguồn này cho mọi quốc gia.”

## Bước 3 — Chunk trả lời câu hỏi “Đoạn nguồn nói chính xác điều gì?”

Chạy `04_chunks`, chọn Table, mở ô original_text.

Chỉ ra hai câu:

> On completion of the probation period, we offer a season ticket loan up to the value of one month's net salary.

> You will need to provide a receipt for the season ticket.

Tài liệu này có một chunk trong snapshot kiểm tra. Citation là `section Season Ticket Loan`.

Lời trình bày: “Chunk giữ văn bản nguồn để hệ thống kiểm tra lại điều kiện và tạo trích dẫn. Nó không chỉ là bản tóm tắt do LLM viết.”

## Bước 4 — Entity trả lời câu hỏi “Những khái niệm nào xuất hiện?”

Chạy `05_entities`, chọn Table.

Xem các cột subject, subject_kind, object, object_kind. Chỉ ra season ticket loan, Employee, one month's net salary và các khái niệm khác trong kết quả.

Lời trình bày: “Entity biểu diễn khái niệm, còn kind phân loại vai trò, quyền lợi, giá trị… Tên Employee tự nó chưa nói nhân viên được hưởng quyền lợi gì; cần đọc Fact và điều kiện.”

## Bước 5 — Fact trả lời câu hỏi “Các khái niệm liên quan thế nào?”

Chạy `06_facts_with_evidence`, chọn Table. Có 8 fact hợp lệ cho tài liệu này ở lần kiểm tra.

Tìm hai dòng:

| business_relation | subject | object | qualifier |
|---|---|---|---|
| HAS_LIMIT | season ticket loan | one month's net salary | limit_type: up to |
| APPLIES_TO | season ticket loan | Employee | condition: On completion of the probation period |

Mở evidence và qualifiers để giải thích vì sao không được chỉ lấy object rồi bỏ điều kiện. Qualifiers trên Neo4j được lưu dưới dạng chuỗi JSON.

Lời trình bày: “Fact là một phát biểu có nguồn. Mỗi Fact giữ relation, evidence, qualifiers và provenance, nên hai phát biểu cùng Entity vẫn có thể có điều kiện hoặc nguồn khác nhau.”

## Bước 6 — Xem hình graph hoàn chỉnh của ví dụ

Chạy `08_graph_paths`, chọn **Graph** thay vì Table.

Query trả hai đường nối dùng chung Fact:

```text
Document → CONTAINS → Chunk → SUPPORTS → Fact
Entity chủ thể → SUBJECT_OF → Fact → OBJECT → Entity đối tượng
```

Chọn một node Fact và xem properties ở bảng chi tiết. Kiểm tra relation, evidence, qualifiers, source_doc và citation. Nếu nhãn node khó đọc, dựa vào properties và Table; không suy label/kind từ màu node.

Giải thích:

- `HAS_LIMIT` nằm ở thuộc tính relation của Fact; không phải tên cạnh vật lý trong mô hình này.
- `SUBJECT_OF` nối chủ thể đến phát biểu, `OBJECT` nối phát biểu đến đối tượng.
- `SUPPORTS` chỉ ra đoạn văn làm căn cứ.
- `LIMIT 6` giữ hình vừa nhìn; không có nghĩa tài liệu chỉ có 6 fact.

## Bước 7 — Demo lấy bằng chứng để trả lời một câu hỏi thật

Câu hỏi giả định: **“Tôi đang thử việc, có được vay vé mùa không và tối đa bao nhiêu?”**

Chạy `07_answer_evidence`, chọn Table. Đây là query lấy bằng chứng, không gọi model và không tự sinh câu trả lời.

Từ HAS_LIMIT và qualifier của APPLIES_TO, trình bày câu trả lời mẫu:

“Theo nguồn này, khoản vay chỉ áp dụng sau khi hoàn thành thử việc; do đó người vẫn đang thử việc chưa đáp ứng điều kiện. Hạn mức là tối đa một tháng lương thực nhận.”

Chỉ trực tiếp vào evidence/citation của hai dòng để chứng minh từng ý. Không thay một tháng lương bằng £2500 của chương trình xe đạp.

Hỏi thêm: **“Ai phê duyệt khoản vay?”**

Kết quả này không có bằng chứng đủ xác định người duyệt. Cách trả lời phù hợp là chưa có thông tin xác nhận, cần hỏi HR. Không suy rằng người duyệt thử việc cũng duyệt khoản vay.

Lưu ý: query demo đã biết tài liệu cần tìm; nó minh họa bước lấy bằng chứng. Luồng chatbot còn cần hiểu câu hỏi, liên kết Entity/tài liệu, ranking, đóng context, gọi LLM và kiểm tra câu trả lời. Không coi query cố định này là toàn bộ search engine.

## Bước 8 — GraphState và loại bằng chứng

Chạy `09_graph_state`: xem schema_version=3, revision=17, ready và generation ở snapshot demo.

Lời trình bày: “GraphState là node quản lý phiên bản dữ liệu, không phải một chính sách HR. Nó giúp phát hiện graph thay đổi trong lúc truy vấn.”

Chạy `10_evidence_types`: xem semantic và document_passage. Snapshot kiểm tra có 6724 semantic, 207 document_passage và 33 fact semantic bị quarantined. Các query nghiệp vụ trong demo loại quarantined; query thống kê vẫn tính chúng để phản ánh đầy đủ dữ liệu lưu.

Lời trình bày: “Document passage giữ đường tới văn bản chưa được biểu diễn thành fact nghiệp vụ. Semantic/type_checked không đồng nghĩa đã được chuyên gia xác nhận đúng 100%.”

## Cách chụp hình đưa vào slide

Nên chụp ba hình:

1. Table counts ở bước 1 — quy mô.
2. Graph paths ở bước 6 — cấu trúc.
3. Table evidence ở bước 7 — hạn mức, điều kiện và nguồn.

Không chụp mật khẩu, API key hoặc toàn bộ .env. Không cần chụp toàn bộ graph vì khó đọc và không chứng minh được đúng quan hệ.

## Chạy lại bộ kiểm tra demo bằng Python

Từ thư mục gốc dự án, dùng Python/môi trường dependency của dự án:

```powershell
$env:NEO4J_URI = 'bolt://127.0.0.1:7688'
python scripts/demo_graph_readonly.py
```

Địa chỉ trên dùng từ Windows; hostname `neo4j:7687` dùng trong mạng Docker. Lệnh chỉ đặt biến môi trường của shell, không chỉnh .env. Script xuất demo.cypher và verified_results.json; không gọi ensure_schema, publish, ingest hoặc LLM.

Nếu môi trường Python dùng `.graph-test-deps` như lần kiểm tra này, thêm đường dẫn dependency đó vào PYTHONPATH trước khi chạy. Không cần cài thêm chỉ để chạy các câu Cypher bằng Browser.

## File đi kèm

- [Câu lệnh copy vào Neo4j Browser](demo.cypher).
- [Kết quả thực tế của 10 truy vấn](verified_results.json).
- [Script chạy read-only](../../scripts/demo_graph_readonly.py).
- [Giải thích đầy đủ cách xây graph](../cach_xay_dung_graph_20261027.md).
