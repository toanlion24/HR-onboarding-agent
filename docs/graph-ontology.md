# Ontology HR

Các node nghiệp vụ dùng label Neo4j `HRGraphV2:Entity`, loại nằm trong `kind`.
Các cạnh nghiệp vụ được reify thành node `Fact`, nối bằng `SUBJECT_OF`, `OBJECT`,
`SUPPORTS`. Không tạo cạnh nghiệp vụ trực tiếp để tránh mất evidence và điều kiện.

| Nội dung | Loại / quan hệ |
|---|---|
| Thành phố | `Location`, `LOCATED_AT` |
| SFIA, grade | `Grade`, `Role HAS_GRADE Grade` |
| Năng lực | `Skill`, `Role HAS_SKILL Skill` |
| KPI | `Metric`, `MEASURED_BY` |
| Trách nhiệm công việc | `Activity`, `HAS_RESPONSIBILITY` |
| Quy tắc có phạm vi/điều kiện | `Rule`, `HAS_CONDITION`, `PROHIBITS` |
| Thông tin công bố | `Information`, `DISCLOSES` |
| Cài phần mềm | `System INSTALLED_ON Equipment` |
| Bước quy trình | `HAS_STEP`, `NEXT_STEP` với ordering rõ trong nguồn |

Tiền/số lượng, thời lượng, tỷ lệ và giới hạn dùng `Value`, giữ đơn vị. `Value`
vẫn scoped theo chunk; không hợp nhất mọi con số giống nhau thành một node.
Phân biệt điều kiện AND/OR, phủ định, giới hạn, nhóm áp dụng và thông tin chưa cấu
hình. Không dùng Benefit để biểu diễn một kỹ năng hoặc nhiệm vụ thông thường.

`app/rag/ontology.py` chứa các domain/range guard bảo thủ. Chúng chạy lúc extract
và validate payload trước publish. Cặp type hợp lệ không chứng minh mệnh đề đúng;
review ngữ nghĩa vẫn cần thiết. Không có auto-merge role theo tên gần giống nhau.

`rule_basis` phân loại fact được review: `statutory_reference`, `simulated_policy`,
`document_requirement`, `legacy_reference`. Không suy nhãn luật từ metadata của cả
tài liệu. Nhãn statutory chỉ ghi nhận nội dung corpus dẫn chiếu luật, không chứng
nhận đã kiểm tra lại luật hiện hành. Evidence và điều kiện luôn đi cùng fact.

Corpus hoạt động là handbook tiếng Anh gốc. Bộ annotation chính sách Việt Nam
và hook tự gắn annotation đã được loại khỏi mã đang dùng. Các báo cáo trước
phục hồi được lưu ngoài cây mã hoạt động, trong `data/backups`.

Xem [hồ sơ phục hồi tiếng Anh](../data/graph_optimization/english_restoration_20261025/report.md).
