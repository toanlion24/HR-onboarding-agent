# Review dự án sau phục hồi tiếng Anh — 25/10/2026

Ưu tiên trước mắt: **sửa chọn evidence trong retrieval, làm upload an toàn và
không chặn server, rồi kiểm định cạnh nghiệp vụ của graph tiếng Anh**.
Không cần dịch lại hoặc thay chính sách để xử lý các lỗi này.

Phạm vi: code hiện tại và scope Neo4j `hr-onboarding-agent`, revision 6,
173 tài liệu tiếng Anh, 1.532 chunk, 6.431 entity, 6.728 fact.
Lượt review không sửa code production, không publish graph và không gọi API LLM.
Các phép thử dùng mock, file tạm hoặc thay một hàm trong tiến trình đánh giá riêng.

## Phát hiện theo ưu tiên

### 1. P1 — Đoạn trả về bị thay sau khi xếp hạng, làm mất evidence đúng

Vị trí: [graph_search.py:270](../../../app/rag/graph_search.py:270),
[graph_search.py:278](../../../app/rag/graph_search.py:278).

Code xếp hạng từng fact theo câu hỏi nhưng khi loại trùng chunk lại lấy
`fullest[key]`, tức đoạn evidence dài nhất trong chunk, thay cho `row` đã được
xếp hạng. Đoạn dài hơn không nhất thiết chứa điều kiện/con số đang được hỏi.
Vì vậy có thể lấy đúng tài liệu nhưng đưa sai đoạn cho model.

Đã đo lại trên cùng graph và cùng 60 case dựa trên nguồn tiếng Anh, trong đó
50 câu có đáp án từ corpus:

| Chế độ | Regression @15 | Holdout cũ @15 | Tổng câu có nguồn đúng |
|---|---:|---:|---:|
| Production hiện tại | 11/26 | 8/24 | **19/50** |
| Chỉ giữ row đã xếp hạng, không thay bằng đoạn dài nhất | 26/26 | 17/24 | **43/50** |

Toàn bộ 50 câu đều có evidence trong graph. Đây là bằng chứng trực tiếp của lỗi
chọn evidence, không phải lỗi API hay thiếu toàn bộ dữ liệu.
Phép đối chứng chỉ thay hàm trong một tiến trình Python và đã kết thúc;
ứng dụng đang chạy vẫn dùng code cũ. Không có tuning vào đáp án hoặc thêm alias.

Khắc phục: giữ passage liên quan tới câu hỏi, đồng thời bổ sung ngữ cảnh điều
kiện khi cần. Không áp dụng máy móc việc lấy quote ngắn nhất: phải kiểm tra tránh
mất điều kiện hưởng/ngoại lệ. Thêm regression cho câu hỏi hạn mức, thời gian báo
trước, nhiều con số và nhiều fact trong cùng chunk. 7 câu còn trượt sau đối chứng
vẫn cần phân tích routing/ranking riêng.

### 2. P1 — Upload thất bại vẫn ghi đè tài liệu gốc

Vị trí: [main.py:133](../../../app/main.py:133),
[service.py:212](../../../app/rag/service.py:212).

`save_upload` ghi thẳng file vào thư mục tài liệu trước khi extract/publish thành
công. Đã tái hiện bằng file tạm và API TestClient: upload nội dung thay thế,
giả lập extraction thất bại, API trả **502**, nhưng file nguồn đã thành
`REPLACEMENT`. Graph cũ được giữ, còn filesystem đã đổi.

Hệ quả: tài liệu trên đĩa và graph không còn cùng phiên bản; lần reindex tiếp theo
có thể sử dụng thay đổi mà người dùng tưởng chưa được chấp nhận.

Khắc phục: upload vào staging, kiểm tra/extract trước, chỉ công bố file khi graph
publish thành công; cần cơ chế rollback/recovery cho cặp file–graph. Không thể coi
transaction Neo4j là transaction cho cả filesystem.

### 3. P1 — Upload chặn event loop và gọi lại toàn bộ pipeline ingest

Vị trí: [main.py:130](../../../app/main.py:130),
[main.py:134](../../../app/main.py:134),
[service.py:51](../../../app/rag/service.py:51).

Route upload là `async` nhưng gọi trực tiếp ingest đồng bộ. Probe chạy một
heartbeat 10 ms song song với ingest giả lập 200 ms: heartbeat về sau **201,93 ms**.
Với cấu hình một worker hiện tại, thao tác ingest dài có thể làm các request khác
không được xử lý/phản hồi kịp.

Ngoài ra, thêm một file sẽ đọc/extract lại tất cả tài liệu hiện có; ingest qua API
không dùng checkpoint của CLI `scripts.reindex_graph`. Tốn API và thời gian ngay
cả khi phần lớn corpus không đổi. Chưa chạy một lần full ingest thật trong review
vì không cần tiêu thụ quota để xác nhận đường gọi này.

Khắc phục: trước hết đưa công việc đồng bộ khỏi event loop; sau đó dùng job ingest
có trạng thái/progress, giới hạn concurrency và cache theo hash nội dung. Chuẩn bị
payload cho tài liệu thay đổi và giữ kiểm tra generation khi publish.

### 4. P2 — Graph tiếng Anh được phục hồi nguyên trạng, nên các lỗi ngữ nghĩa cũ cũng trở lại

Bằng chứng: [graph_diagnostics.json](graph_diagnostics.json), đối chiếu với bản
snapshot tiếng Anh đã được xác minh khớp graph hoạt động.

Ví dụ đang có:

```text
Associate Designer --HAS_AMOUNT--> Grade: 8
Delivery Director --HAS_AMOUNT--> SFIA Level 6
Lead Content Designer --HAS_AMOUNT--> 11
  evidence: Grade: 11
```

Đây là cấp bậc, không phải amount; cần `HAS_GRADE → Grade` hoặc cách biểu diễn cấp
bậc được định nghĩa rõ. Có **11 self-loop** cần đọc từng trường hợp.
**756/6.728 fact** bị ít nhất một guard ontology hiện tại gắn cờ, gồm sai
domain/range, cấp bậc thành amount hoặc thiếu dấu hiệu thứ tự bước.

**Không được diễn giải 756 là số cạnh sai đã chấm tay**: ontology cũ và mới khác
nhau, một số trường hợp cần đổi type/predicate mà vẫn giữ ý đúng. Guard không
chứng minh entailment. Chưa lấy mẫu độc lập để đo precision của toàn graph này.

Việc restore bỏ qua guard ontology mới là chủ đích để phục hồi đúng bản gốc,
không phải lỗi import. Ingest thông thường vẫn kiểm tra guard. Vì vậy graph lịch
sử và graph được extract lại có thể khác chất lượng/cấu trúc.

Khắc phục: review mẫu cạnh tiếng Anh, bắt đầu từ số liệu/cấp bậc/eligibility/negation;
sửa có provenance và lưu lại quyết định, không xóa hàng loạt 756 fact chỉ theo guard.

### 5. P2 — 319 chunk có văn bản nhưng không có fact để retrieval đi tới

Vị trí: [graph_search.py:154](../../../app/rag/graph_search.py:154).
Graph có **319/1.532 chunk không có fact**. Mọi tài liệu đều có ít nhất một fact,
nhưng độ phủ bên trong tài liệu chưa đầy đủ.

Candidate query bắt buộc đi qua `Chunk-SUPPORTS-Fact`; vì thế các chunk này không
thể được trả về trực tiếp như một passage từ chính chunk đó. Có thể nội dung được
giữ một phần ở chunk chồng lấn, nên không coi toàn bộ 319 chunk là thông tin đã mất.
Một số chỉ là heading/mục lục và không cần cạnh nghiệp vụ; một số chứa mô tả năng
lực hoặc chính sách cần rà tiếp.

Khắc phục: phân loại chunk thiếu fact, đo độ phủ theo điều khoản thực chất; bổ
sung mệnh đề có evidence cho nội dung hữu ích. Nếu cho phép truy vấn toàn văn chunk
trong Neo4j, phải đánh dấu rõ evidence văn bản với quan hệ nghiệp vụ đã trích, và
kiểm tra riêng chất lượng hai lớp. Không cần vector/SQLite để làm việc này.

### 6. P2 — Runtime không kiểm tra citation hợp lệ và tính đúng của số liệu trả lời

Vị trí: [service.py:132](../../../app/rag/service.py:132),
[answer_checks.py:5](../../../app/rag/answer_checks.py:5).

Post-check hiện chỉ dò một số cụm cộng quyền lợi bằng regex. Đã mock nguồn duy
nhất ghi 12 ngày, cho model trả `Bạn được 999 ngày phép [99].`: hệ thống trả nguyên
câu đó, `answer_mode=generated`, dù chỉ có một source.

Đây là kiểm tra khả năng chặn lỗi của runtime, không phải kết quả một model thật
đã trả sai trong review. Nó xác nhận prompt/citation format chưa được kiểm chứng
bằng code. Kiểm tra citation ở script chấm không bảo vệ response runtime.

Khắc phục: kiểm tra citation tồn tại trong sources; phân biệt thiếu citation,
citation không hỗ trợ claim và số liệu/đơn vị không khớp. Không tự sửa số bằng
keyword; khi không đủ căn cứ thì tạo lại câu trả lời hoặc báo thiếu bằng chứng.

### 7. P2 — Trạng thái approved đang là mặc định kỹ thuật, không phải phê duyệt HR

Vị trí: [prompts.py:3](../../../app/rag/prompts.py:3),
[loaders.py:79](../../../app/rag/loaders.py:79).

File mới không có metadata vẫn được gán `status=approved`, `approved_by=HR`.
Probe `new_unreviewed.md` với manifest rỗng xác nhận điều này. Nếu dùng status để
phân biệt tài liệu đã kiểm duyệt, luồng hiện tại không đáp ứng ý nghĩa đó.

Khắc phục: tách trạng thái có thể index với trạng thái được phép trả lời; tài liệu
mới mặc định draft/pending, có thao tác duyệt rõ. Nếu demo cố ý tự chấp nhận upload,
cần đặt tên metadata đúng ý nghĩa thay vì ghi HR đã phê duyệt.

### 8. P2 — Thiếu phạm vi nguồn ở cấp quốc gia/doanh nghiệp khi trả lời HR

173/173 Document trong snapshot hiện không có country. Retrieval và context có
trường country nhưng không có bước ngăn câu hỏi theo quốc gia khác lấy policy
handbook gốc như chính sách của nơi người dùng đang làm việc.

Nguồn tiếng Anh có thể giữ nguyên; việc cần làm là gắn phạm vi Made Tech/handbook
gốc và làm rõ khi câu hỏi yêu cầu áp dụng cho công ty/quốc gia khác. Không được
suy tính hợp pháp hay tính hiện hành của mọi nội dung từ việc đã import thành công.
Review này không thẩm định lại luật hoặc các hợp đồng phúc lợi trong handbook.

## Phần đã kiểm tra tốt và giới hạn phép đo

- Neo4j hoạt động và các kiểm tra cấu trúc/provenance đều bằng 0 lỗi: thiếu
  subject/object/source, sai scope/version/status, entity mồ côi, chunk rỗng,
  thiếu alias. Đây là toàn vẹn lưu trữ, không phải precision ngữ nghĩa.
- **75/75 test hiện hành qua**, có Neo4j thật trong scope riêng, không skip:
  [tests.log](tests.log). Các lỗi provider trong log là mock của unit test.
- Cùng 60 case, 50 supported có nguồn trong graph. Bộ `holdout` đã được dùng
  nhiều lần trước đây, không còn là tập kiểm định độc lập chưa quan sát.
- Ablation chỉ chứng minh nguyên nhân passage replacement trên bộ này; chưa
  chứng minh chất lượng câu trả lời model hoặc bảo toàn mọi điều kiện trong corpus.
- Không chấm câu trả lời LLM thật, không sử dụng key Gemini/Groq trong lượt review.
- Fingerprint graph giữ nguyên:
  `a23046417c74a5a35bf067dcb70ef7d9c3ae74691c88e784930784018aec5e10`.

## Thứ tự khắc phục đề xuất

1. Sửa chọn passage, thêm regression giữ đúng evidence và điều kiện; đo lại cả hai
   bộ nguồn tiếng Anh, kiểm tra thủ công các câu nhiều con số.
2. Upload staging/rollback và ingest job không chặn event loop; sau đó giảm phạm vi
   re-extraction bằng hash/checkpoint.
3. Kiểm tra citation và số liệu trong response runtime.
4. Rà cạnh ngữ nghĩa tiếng Anh và 319 chunk thiếu fact, giữ nguyên nội dung gốc.
5. Hoàn thiện metadata phê duyệt/phạm vi nguồn; tạo bộ holdout mới và chấm câu trả
   lời thật sau khi retrieval đã sửa.

Các phát hiện trên chưa được sửa trong lượt review này.

## Bằng chứng tái hiện

- [Baseline production](baseline/neo4j_primary_evaluation.json).
- [Đối chứng giữ passage đã xếp hạng](ablation_keep_ranked_passage/neo4j_primary_evaluation.json).
- [Mô tả phép đối chứng](ablation_method.json).
- [Probe upload/event loop/approval/citation](probes.json), [mã probe](probes.py).
- [Chẩn đoán graph](graph_diagnostics.json).
