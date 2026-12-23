# Cách xây dựng Knowledge Graph trong HR Graph Assistant

Tài liệu phục vụ trình bày đề tài với giảng viên, đối chiếu code hiện tại và snapshot Neo4j revision 17 đã kiểm tra ngày 27/10/2026. Phân biệt rõ cơ chế được lập trình với nguồn gốc lịch sử của từng fact; không khẳng định toàn bộ graph được một model duy nhất sinh trong một lần chạy.

## 1. Mục tiêu và cách tiếp cận

Dự án chuyển tài liệu HR từ văn bản sang một đồ thị có cấu trúc để tìm các thông tin như quyền lợi, điều kiện áp dụng, mức tiền, thời lượng và quy trình. Đồ thị giữ cả đoạn nguồn, giúp chatbot có thể trả lời kèm citation và kiểm tra lại điều kiện thay vì chỉ dựa vào tên node hoặc một con số rời rạc.

Đây là pipeline kết hợp: LLM đề xuất thông tin có cấu trúc; Python kiểm tra, chuẩn hóa và tạo định danh; Neo4j lưu graph cùng provenance. Neo4j không tự đọc tài liệu để hiểu chính sách. Trong luồng ingest, LLM được gọi qua client và model cấu hình trong settings; không phải tên model của trợ lý đang sửa code quyết định model trích xuất.

Luồng tổng quát:

```text
Tài liệu gốc + metadata
        ↓
Đọc và chia thành Chunk có vị trí nguồn
        ↓
LLM trích xuất Subject – Relation – Object + evidence + qualifiers
        ↓
Kiểm tra nguyên văn, loại Entity, quan hệ và provenance
        ↓
Chuẩn hóa, tạo ID, khử trùng lặp
        ↓
Bổ sung liên kết đoạn nguồn cho chunk chưa có fact
        ↓
Tạo payload và kiểm tra toàn bộ batch
        ↓
Ghi Document / Chunk / Entity / Fact trong transaction Neo4j
        ↓
Cập nhật revision/generation để truy xuất đúng phiên bản
```

## 2. Dữ liệu đầu vào

Corpus đã index gồm 173 tài liệu Markdown tiếng Anh từ Made Tech Handbook. Đây là chính sách của tổ chức trong phạm vi nguồn đó; không mặc định là quy định áp dụng tại Việt Nam chỉ vì chatbot trả lời tiếng Việt.

Loader hỗ trợ thêm TXT, PDF, CSV, XLSX và XLS. Tuy nhiên, khả năng đọc nhiều định dạng không có nghĩa snapshot hiện tại được xây từ tất cả các loại này. Markdown được đọc theo heading; PDF theo trang; CSV và Excel theo dòng/bảng với citation tương ứng. PDF hiện dùng text extraction, không có cơ sở để tuyên bố đã hỗ trợ OCR mọi tài liệu scan.

`metadata.json` cung cấp metadata tài liệu: department, version, status, approved_by, effective_from, language, country, organization, policy_type, legal_review_status và approval_sha256. `entity_metadata.json` bổ sung thông tin Entity như display name, aliases, description và tags.

Metadata mô tả phạm vi, trạng thái và xuất xứ. Nhãn approved hoặc legal_review_status không tự chứng minh nội dung đã được chuyên gia pháp lý xác nhận.

## 3. Chia tài liệu thành Chunk

Markdown được chia theo heading trước, sau đó ghép theo đoạn văn. Chunk giữ nội dung và citation dạng `section Season Ticket Loan`. Cấu hình mặc định trong `chunk_text` có ngưỡng mục tiêu 1.200 ký tự, overlap 160 ký tự từ cuối chunk trước.

Đây là ký tự, không phải token. Thuật toán ưu tiên giữ đoạn; một đoạn đơn quá dài có thể làm chunk vượt ngưỡng 1.200. Overlap là lát ký tự nên không bảo đảm tự động giữ đầy đủ mọi điều kiện. Khi trả lời, hệ thống còn dùng surrounding context và các chunk lân cận để giảm mất ngữ cảnh.

Ví dụ nội dung nguồn:

> On completion of the probation period, we offer a season ticket loan up to the value of one month's net salary.

Chunk lưu câu này nguyên văn, thay vì chỉ giữ bản tóm tắt “có khoản vay”. Nhờ đó điều kiện hoàn thành thử việc và phạm vi hạn mức vẫn có thể được đối chiếu.

## 4. Ontology: những loại khái niệm và quan hệ được phép

Code định nghĩa 16 loại Entity: Organization, Department, Role, Policy, Procedure, Benefit, Equipment, System, Value, Location, Skill, Metric, Grade, Activity, Rule và Information.

Các node này có label vật lý `Entity`; loại nghiệp vụ được lưu trong thuộc tính `kind`. Không nên trình bày như thể mọi Benefit đều được tạo bằng label Neo4j `:Benefit` trong schema hiện tại.

Danh sách quan hệ nghiệp vụ được giới hạn trong 29 loại. Ví dụ:

| Quan hệ nghiệp vụ | Ý nghĩa |
|---|---|
| APPLIES_TO | Chính sách/quyền lợi áp dụng cho đối tượng |
| REQUIRES / HAS_CONDITION | Yêu cầu hoặc điều kiện |
| HAS_LIMIT / HAS_AMOUNT | Hạn mức hoặc số tiền |
| HAS_DURATION / HAS_RATE | Thời lượng hoặc tỷ lệ |
| HAS_STEP / NEXT_STEP | Bước và thứ tự quy trình |
| ELIGIBLE_FOR | Đối tượng đủ điều kiện hưởng quyền lợi |
| SUBMITS_TO / MANAGED_BY | Nơi nộp hoặc bên quản lý |
| PROHIBITS / RECOMMENDS | Cấm hoặc khuyến nghị |

LLM không được tùy ý tạo loại ngoài danh sách. Python chuẩn hóa một số relation alias và role alias được khai báo. Ví dụ employee/employees/nhân viên có thể được chuẩn về Employee. MANAGED_BY không đồng nghĩa APPROVED_BY; không được suy quyền duyệt từ vai trò quản lý.

## 5. LLM trích xuất gì?

Mỗi chunk được đưa vào extraction prompt cùng đường dẫn tài liệu. Model phải trả JSON array, với mỗi phần tử có source, source_label, relation, target, target_label, evidence và qualifiers.

Ví dụ minh họa định dạng:

```json
{
  "source": "season ticket loan",
  "source_label": "Benefit",
  "relation": "HAS_LIMIT",
  "target": "one month's net salary",
  "target_label": "Value",
  "evidence": "we offer a season ticket loan up to the value of one month's net salary.",
  "qualifiers": {"limit_type": "up to"}
}
```

Phần source/relation/target/evidence/qualifiers ở ví dụ này tương ứng một fact có thật trong snapshot; hai nhãn Entity trong JSON là cách minh họa request trích xuất, không phải trích lại raw response lịch sử.

Code có nhánh đặc biệt cho một số cấu hình Gemini 2.5 Flash: model có thể trả khoảng dòng evidence_start_line/evidence_end_line để Python lấy lại nguyên văn. Các model khác dùng nhánh prompt/JSON thông thường. Không nói mọi model hiện tại đều dùng JSON schema và line-range mode.

LLM trích xuất qua client của ingest, còn query planning và sinh câu trả lời là các tác vụ khác. Gateway Gemini/Groq dùng khi trả lời không đồng nghĩa extraction tự động có cùng chuỗi failover: extraction hiện gọi `llm_client.chat.completions.create` trực tiếp.

## 6. Kiểm tra trước khi đưa vào graph

Có nhiều lớp kiểm tra, nhưng chúng không phải bộ chứng minh mọi phát biểu là đúng:

1. **Cấu trúc JSON:** response phải là array; mỗi fact phải có các trường bắt buộc, không rỗng.
2. **Từ vựng ontology:** source/target phải có loại hợp lệ, relation phải nằm trong danh sách cho phép.
3. **Bằng chứng:** `source_span` chỉ nhận đoạn liên tục trong chunk. Có xử lý khác biệt Markdown/kiểu dấu; evidence lưu lại vẫn là substring gốc, không phải bản diễn đạt lại của LLM.
4. **Qualifiers:** là map string→string; giá trị phải được lấy từ evidence. Qualifier không nguyên văn bị loại, với đoạn nguồn được giữ làm căn cứ thay vì giữ một điều kiện do model tự đặt.
5. **Domain/range:** ví dụ HAS_AMOUNT/HAS_LIMIT phải đi tới Value, HAS_GRADE phải đi từ Role tới Grade, ELIGIBLE_FOR đi từ Role tới Benefit/Policy/Procedure.
6. **Một số lỗi nghiệp vụ đã biết:** chặn self-loop cùng loại/tên; chặn grade bị gán thành amount; NEXT_STEP cần tín hiệu thứ tự trong văn bản. Không suy thứ tự chỉ từ vị trí hai node.
7. **Provenance toàn batch:** Fact phải trỏ đúng Document/Chunk/version/status; endpoints phải tồn tại; evidence phải khớp chunk.

Một evidence nguyên văn vẫn có thể bị gán predicate sai. Vì vậy type_checked chỉ nói qua các bộ kiểm tra tương ứng, không đồng nghĩa human-reviewed hoặc semantic correctness 100%.

## 7. Định danh và nối dữ liệu

Các ID được tạo ổn định bằng SHA-256:

- Document ID: dựa trên đường dẫn nguồn.
- Chunk ID: dựa trên Document ID, version, thứ tự chunk và nội dung.
- Entity không thuộc Value: dựa trên loại và tên đã normalize.
- Entity Value: thêm phạm vi chunk để không gộp các giá trị giống chữ/số nhưng khác ngữ cảnh.
- Fact ID: dựa trên chunk, source Entity, relation, target Entity, evidence và qualifiers.

Normalize dùng Unicode NFKC, casefold và chuẩn khoảng trắng. Vì Entity không phải Value có ID dùng chung theo loại/tên, graph có khả năng liên kết xuyên tài liệu khi chúng thật sự dùng cùng Entity chuẩn hóa. Không đúng nếu nói tất cả Entity đều chỉ sống trong từng chunk.

Tuy vậy, đây chưa phải entity resolution ngữ nghĩa hoàn chỉnh: hai tên khác nhau có thể chưa được gộp, còn cùng tên chưa chắc luôn cùng nghĩa. Alias giúp tìm kiếm và chuẩn hóa có kiểm soát, không tự chứng minh hai chính sách tương đương.

## 8. Schema Neo4j: vì sao Fact là node?

Schema logic:

```mermaid
flowchart LR
    D[Document] -->|CONTAINS| C[Chunk: nguyên văn nguồn]
    C -->|SUPPORTS| F[Fact: relation, evidence, qualifiers, provenance]
    S[Entity chủ thể] -->|SUBJECT_OF| F
    F -->|OBJECT| O[Entity đối tượng]
```

Quan hệ nghiệp vụ HAS_LIMIT, APPLIES_TO… nằm trong thuộc tính `relation` của Fact. Các cạnh vật lý chính ở đây là CONTAINS, SUPPORTS, SUBJECT_OF và OBJECT. Mô hình đưa phát biểu thành node độc lập thường được gọi là reified fact.

Lý do lựa chọn:

- Cùng một chủ thể và đối tượng có thể có nhiều phát biểu với evidence, điều kiện hoặc version khác nhau.
- Có thể truy ngược Fact về chunk và tài liệu cụ thể.
- Có thể gắn review_status, evidence_kind và cách ly một fact mà vẫn giữ nguồn.
- Thuận tiện kiểm tra số liệu và điều kiện khi chatbot trích dẫn.

Đổi lại, nhiều node/cạnh hơn và truy vấn dài hơn so với triple trực tiếp. Một quan hệ nghiệp vụ Entity→Fact→Entity cần hai cạnh vật lý; hai bước nghiệp vụ thường cần bốn cạnh vật lý.

Ngoài graph nội dung có node GraphState giữ schema_version, ready, revision và generation. Label lịch sử HRGraphV2 vẫn xuất hiện trong Cypher, nhưng GraphState xác định phiên bản schema hiện tại là 3.

## 9. Ví dụ có thật: Season Ticket Loan

Hai Fact trong snapshot cùng trỏ về một chunk của benefits/season_ticket_loan.md:

| Chủ thể | Relation | Đối tượng | Qualifier |
|---|---|---|---|
| season ticket loan | HAS_LIMIT | one month's net salary | limit_type = up to |
| season ticket loan | APPLIES_TO | Employee | condition = On completion of the probation period |

Cách hiểu: chương trình có hạn mức tới một tháng lương thực nhận, và áp dụng sau khi hoàn thành thử việc. Không biến hạn mức này thành £2500 — đó là hạn mức của chương trình xe đạp ở tài liệu khác.

Nếu người dùng hỏi ai phê duyệt khoản vay, hai fact trên không trả lời được. Việc có người duyệt kết thúc thử việc ở tài liệu khác cũng không tự tạo ra quan hệ người đó duyệt khoản vay. Đây là giới hạn bằng chứng cần trình bày trung thực khi báo cáo multi-hop.

Citation trong graph là vị trí nguồn như `section Season Ticket Loan`. Các nhãn [1], [2] được cấp lúc đóng gói context trả lời; không phải ID vĩnh viễn của Fact trên Neo4j.

## 10. Chunk không trích được fact được xử lý thế nào?

`add_missing_passages` bổ sung liên kết nguyên văn cho chunk có nội dung nhưng chưa có fact: Information → Fact có relation INCLUDES → Value đại diện đoạn văn. Các fact này được đánh dấu evidence_kind=document_passage và review_status=source_text.

Mục đích là giữ khả năng tìm đoạn nguồn ngay cả khi LLM chưa biểu diễn được nó thành quan hệ nghiệp vụ. Đây là liên kết tài liệu, không nên tính thành một quy tắc HR mới được suy ra.

## 11. Ghi Neo4j và cập nhật

Payload gồm documents, chunks, entities và facts được chuẩn bị/kiểm tra trước khi publish. Neo4j có constraints theo scope và định danh để hạn chế trùng dữ liệu. Khi ghi, hệ thống MERGE Entity, tạo Fact/Chunk và các cạnh nguồn trong transaction. Nếu thiếu endpoints/chunks hoặc số Fact tạo không khớp, transaction bị rollback.

Luồng ingest so source_sha256 và metadata fingerprint để bỏ qua tài liệu không đổi. Chunk extraction có cache theo nội dung, source, citation, metadata, model/base URL, extraction prompt và mã schema/ontology trong cache key. Nhờ đó có thể tái sử dụng kết quả thay vì gọi LLM lại cho chunk chưa đổi.

Khi cập nhật nguồn, luồng bình thường publish theo các nguồn thay đổi, thay thế phần Document/Chunk/Fact của các nguồn đó, giữ các nguồn khác. Entity không còn cạnh được dọn. GraphState cập nhật revision/generation; expected_generation giúp phát hiện graph đổi trong lúc chuẩn bị batch. Có tùy chọn reset ở tầng store nhưng không phải mọi ingest đều xóa graph.

Nếu extraction/validation thất bại trước publish, graph đang công bố được giữ lại. Tài liệu upload mới đi qua staged preview/approval; có journal hỗ trợ phục hồi trường hợp file đã được cài nhưng process bị gián đoạn quanh lúc commit. Không nên mô tả đây là bảo đảm tuyệt đối mọi tình huống sự cố đều đã được kiểm thử.

## 12. Số liệu và cách trình bày kết quả

Theo snapshot revision 17 dùng trong benchmark ngày 27/10/2026:

| Thành phần | Số lượng |
|---|---:|
| Document | 173 |
| Chunk | 1.532 |
| Entity | 6.736 |
| Fact | 6.931 |
| GraphState | 1 |
| Tổng node | 15.373 |
| Tổng cạnh vật lý | 22.325 |

Trong 6.931 Fact có 6.724 evidence_kind=semantic và 207 document_passage. Có 33 fact mang review_status=quarantined; chúng còn trong snapshot nhưng retrieval chuẩn loại bỏ. 5.972 fact mang type_checked, không thể gọi là 5.972 fact đã được người duyệt xác nhận toàn bộ nội dung. Nhãn semantic phân loại loại bằng chứng, không phải chứng nhận đúng ngữ nghĩa.

Số node/cạnh cho thấy quy mô lưu trữ, không phải độ chính xác. Benchmark gần nhất 30 cặp câu vẫn có retrieval bỏ sót nguồn và fallback thiếu ý; chưa chứng minh iterative multi-hop có dependency thật. Chất lượng graph cần xét thêm độ đúng quan hệ, điều kiện, provenance và khả năng lấy đúng bằng chứng.

## 13. Đoạn trình bày ngắn trước giảng viên

“Em xây graph theo hướng trích xuất có kiểm soát từ tài liệu HR. Trước hết em đọc tài liệu, chia thành các chunk có vị trí nguồn và metadata. LLM đề xuất các bộ chủ thể–quan hệ–đối tượng, kèm evidence nguyên văn và qualifiers giữ điều kiện. Sau đó Python kiểm tra ontology, evidence và provenance, tạo ID ổn định và ghi vào Neo4j trong transaction. Điểm chính của thiết kế là mỗi phát biểu được lưu thành node Fact, nối với Entity và Chunk nguồn, nên có thể truy vết và trích dẫn khi trả lời. Em phân biệt fact nghiệp vụ với liên kết đoạn văn và không coi việc có một đường đi trong graph là đã chứng minh quyền lợi hay thẩm quyền mới.”

## 14. Vị trí triển khai để đối chiếu

- [Đọc tài liệu và chunking](../app/rag/loaders.py).
- [Extraction prompt và metadata mặc định](../app/rag/prompts.py).
- [Gọi LLM và kiểm tra kết quả trích xuất](../app/rag/retrievers.py).
- [Loại Entity, relation và stable ID](../app/rag/graph_schema.py).
- [Kiểm tra domain/range](../app/rag/ontology.py).
- [Đối chiếu evidence nguyên văn](../app/rag/evidence.py).
- [Cache và staged upload](../app/rag/ingestion.py).
- [Liên kết đoạn văn bổ sung](../app/rag/passages.py).
- [Payload, constraints, transaction và GraphState](../app/rag/neo4j_store.py).
- [Điều phối ingest/cập nhật nguồn](../app/rag/service.py).
