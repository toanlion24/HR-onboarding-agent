# Phục hồi corpus và graph tiếng Anh — 25/10/2026

Đã phục hồi theo yêu cầu của người dùng. Corpus hoạt động là **Made Tech Handbook
tiếng Anh gốc**, không còn bản chính sách Việt Nam mô phỏng trong `data/documents`
hay scope Neo4j chính. Ứng dụng đã build và khởi động lại.

## Dữ liệu đã phục hồi

| Mục | Kết quả |
|---|---:|
| Tài liệu Markdown | 173 |
| Tổng file, gồm ảnh và entity metadata | 183 |
| Chunk | 1.532 |
| Entity | 6.431 |
| Fact | 6.728 |
| Tổng node, gồm GraphState | 14.865 |
| Quan hệ vật lý | 21.716 |
| Revision hoạt động mới | 6 |

Nguồn file: `data/backups/vietnam_localization_20261022/documents/`.
Hai bộ `documents/` và `precutover_documents/` được đối chiếu: 183 file có hash
giống nhau. File hoạt động đã được thay bằng bản sao nguyên byte của bộ gốc,
không dịch hoặc trích xuất lại bằng API.

Nguồn graph: `data/backups/neo4j_20261022_110325_297486.json`.
Phục hồi nguyên trạng các Document/Chunk/Entity/Fact và liên kết nguồn. GraphState
được cấp generation mới và tăng revision để làm mất hiệu lực cache cũ. Không
khôi phục số revision cũ để tránh dùng lại cache của trạng thái trước đó.

## Bản tiếng Việt đã được loại khỏi dữ liệu hoạt động

- Toàn bộ thư mục `data/documents` cũ được chuyển vào backup; không trộn với file Anh.
- Các node/cạnh của bản Việt hóa trong scope `hr-onboarding-agent` được thay bằng
  graph tiếng Anh trong một transaction có kiểm tra generation.
- Thư mục staging `data/localization_vi` cũng được chuyển vào backup.
- Bỏ hook tự gắn 55 annotation chính sách Việt Nam khỏi `prepare_payload`.
- README và trang tổng hợp đánh giá đã ghi lại corpus đang hoạt động. Báo cáo,
  fixture và code hỗ trợ Việt hóa cũ là lịch sử; không được dùng như điểm đánh giá
  của graph tiếng Anh hiện tại.

Bản dự phòng trước phục hồi nằm tại:
`data/backups/before_english_restore_20261025_064108_154882/`.
Trong đó có `vietnamese_documents/`, `vietnamese_staging/`,
`graph_before_restore.json` và `restoration.json`.
Đây là bản lưu để hoàn tác, không phải dữ liệu ứng dụng truy xuất.

## Kiểm tra

Xem [trạng thái phục hồi](../../english_restoration.json),
[đối chiếu trực tiếp với Neo4j](acceptance.json),
[HTTP smoke](http_smoke.json) và [kiểm tra retrieval](neo4j_primary_evaluation.md).

- Hash của toàn bộ 183 file hoạt động khớp bộ tiếng Anh gốc.
- Thuộc tính/label của các node dữ liệu và toàn bộ quan hệ vật lý được đối chiếu
  với snapshot, không dựa vào elementId vốn thay đổi sau import.
- Không có language `vi`, version `vi-*` hoặc annotation `vn-hr-reviewed-*` trong
  graph hoạt động. Alias tiếng Việt vốn có trong graph tiếng Anh có thể được giữ
  nguyên để hỗ trợ câu hỏi tiếng Việt.
- Các kiểm tra thiếu endpoint, thiếu provenance, sai scope/version/status, chunk
  rỗng, entity mồ côi và thiếu alias đều bằng 0.
- Bộ test chạy 89 trường hợp: **87 qua, 2 bỏ qua** vì hai kiểm tra nguồn của corpus
  Việt Nam không còn áp dụng. Có test tích hợp Neo4j trong scope riêng. Log:
  `data/english_restoration_tests.log`.
- Phục hồi lịch sử vẫn kiểm tra identity, evidence và provenance. Riêng guard
  ontology mới được bỏ qua cho thao tác restore này để không sửa/lược bỏ cạnh cũ.
  Ingest/publish thông thường vẫn kiểm tra ontology; có test xác nhận điều đó.
- Không gọi Gemini/Groq hoặc chạy lại model để phục hồi/chấm retrieval.

## Kết quả retrieval cần phân biệt với kết quả phục hồi

| Bộ nguồn tiếng Anh | Có evidence trong graph | Hit@15 | Hit@5 | Hit@1 |
|---|---:|---:|---:|---:|
| Regression | 26/26 | 11/26 | 11/26 | 8/26 |
| Holdout cũ | 24/24 | 8/24 | 6/24 | 4/24 |

Cả 50 câu được hỗ trợ đều có evidence trong graph đã phục hồi, nhưng retrieval
hiện tại chỉ tìm đúng evidence ở top 15 cho **19/50 câu**. Bộ này gồm câu hỏi Anh
và Việt dựa trên tài liệu tiếng Anh. Tổng 60 case còn bao gồm các câu ngoài phạm vi.
24 lượt truy vấn đồng thời không lỗi; graph không thay đổi trong phép đo.

Phục hồi đã khớp dữ liệu gốc, nhưng **không đồng nghĩa chất lượng retrieval đã
đạt yêu cầu**. Code routing/ranking hiện tại đã thay đổi trong giai đoạn Việt hóa;
cần đánh giá riêng sự tương thích với corpus Anh và các cạnh trích xuất cũ. Lượt
này giữ nguyên graph theo yêu cầu, không thêm cạnh hoặc thay chính sách để nâng điểm.
Không dùng điểm 159/160 hoặc 67/160 của corpus Việt hóa để mô tả trạng thái hiện tại.
