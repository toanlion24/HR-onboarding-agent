# Dọn dẹp dự án — 25/10/2026

Đã bỏ các công cụ và dữ liệu thử nghiệm không còn phục vụ corpus tiếng Anh đang
hoạt động. Không sửa nội dung tài liệu hoặc graph Neo4j trong lượt dọn dẹp này.

## Đã xử lý

- **37 file mã/test/fixture cũ được xóa khỏi cây mã hoạt động**: công cụ dịch,
  preview/publish/audit Việt hóa; bộ tạo/chấm 200 câu theo chính sách Việt Nam;
  script thu/chấm 50 câu cũ và probe một lần; bộ sửa graph dựa trên corpus Việt
  Nam; importer SQLite một lần; module 55 annotation và evidence tương ứng;
  fixture/test chỉ áp dụng cho dữ liệu đã ngừng dùng; báo cáo nghiên cứu Việt hóa.
- **19 log tạm được xóa**: log dịch, thử provider, collection và các lượt test cũ.
- **4 thư mục bytecode cache được xóa** trong app/scripts/tests.
- **32 mục lịch sử được chuyển khỏi thư mục làm việc thường dùng**, gồm báo cáo,
  snapshot đánh giá và hồ sơ migration cũ. Không bỏ bằng chứng phục hồi.

Danh sách từng đường dẫn, hash mã đã gỡ và đích lưu lịch sử nằm trong
[manifest.json](manifest.json). Trước khi xóa mã cũ, đã đóng gói một bản trong:
`data/backups/retired_20261025_064952/retired_code.zip`.
Các báo cáo lịch sử được giữ cùng cấu trúc đường dẫn dưới thư mục backup này.

## Cây mã còn dùng

Giữ **13 script** phục vụ backup, reindex, cập nhật metadata/alias, đo retrieval,
thu câu trả lời, thử tải/API và phục hồi/kiểm chứng dữ liệu tiếng Anh.

Giữ các test ontology, metadata và câu hỏi tiếng Việt vẫn hữu ích cho runtime;
tách chúng khỏi test phụ thuộc dữ liệu Việt hóa. Bộ test hiện hành có **75 test**,
không có test bị bỏ qua trong lượt xác minh cuối.

Xóa nhánh tự chọn fixture Việt hóa khỏi evaluator. Chuyển output cập nhật alias
về thư mục `maintenance` thay cho tên `vi200_optimized`. Sửa các hướng dẫn, liên
kết README và trang tổng hợp để không trỏ vào công cụ đã gỡ.

Giữ nguyên `.env`, cấu hình Docker, công cụ kiểm thử cần dùng, toàn bộ 173 tài
liệu tiếng Anh, các bản backup nguồn/Neo4j và công cụ phục hồi tiếng Anh.

## Xác minh

- **75/75 test qua**, gồm Neo4j thật trong scope riêng; không skip.
  [Log kiểm thử](tests.log). Lỗi provider trong log gateway là trường hợp giả lập.
- 44 file Python còn dùng compile được; không có import trỏ tới script đã xóa.
- Hash toàn bộ **183 file nguồn hoạt động** khớp bộ tiếng Anh đã phục hồi.
- Fingerprint graph trước/sau giống nhau; Neo4j vẫn revision **6**, **6.728 fact**.
- Đã build và khởi động lại container; health và stats đều HTTP 200.

Chi tiết: [verification.json](verification.json).
