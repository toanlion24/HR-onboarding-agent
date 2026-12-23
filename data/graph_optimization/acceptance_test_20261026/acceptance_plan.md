# Kế Hoạch Nghiệm Thu Câu Trả Lời Cuối Cùng (Final Answer Acceptance Plan)
**Dự án**: `hr-onboarding-agent`  
**Ngày thực hiện**: 26/10/2026  
**Thư mục Nghiệm Thu**: `data/graph_optimization/acceptance_test_20261026/`  
**Scope đồ thị**: `hr-onboarding-agent` (Primary Production Graph, Revision 17)

---

## 1. Mục Đích & Phạm Vi
Đợt nghiệm thu này là bước đánh giá chất lượng cuối cùng nhằm **chốt nghiệm thu đồ án `hr-onboarding-agent`**. Đợt nghiệm thu tiến hành đóng băng toàn bộ hệ thống hiện tại, chạy bộ 50 câu hỏi cố định qua luồng sinh câu trả lời thực tế của ứng dụng (`retrieval` $\rightarrow$ `LLM gateway` $\rightarrow$ `answer-checks / fallback` $\rightarrow$ `response`), sau đó đối chiếu trực tiếp với tài liệu nguồn để chấm điểm ngữ nghĩa.

### Phạm Vi & Quyền Thực Hiện:
- **Được phép**: Gọi model thật (`gemini-3.5-flash-lite`, fallback `openai/gpt-oss-120b`) qua endpoint `/api/chat` của container đang chạy trên cấu hình `.env` hiện tại.
- **Tuyệt đối tuân thủ**:
  - Không in, không lưu hay gửi secrets/API keys vào logs, artifacts, Git hoặc tin nhắn chat.
  - Không thay đổi provider, model, không thêm API key hay nâng gói trả phí.
  - Không sửa đổi đồ thị Neo4j, tài liệu nguồn (183 tệp trong `data/documents/`), ontology, alias hay retrieval trong suốt lượt đo.
  - Không deploy hoặc restart container ứng dụng trong lúc đo.
  - Không thay đổi câu hỏi hay rubric sau khi đã nhìn thấy câu trả lời.
  - Bộ câu hỏi là tập nghiệm thu do AI Agent biên soạn nội bộ, không tuyên bố là tập kiểm định của bên thứ ba độc lập.

---

## 2. Snapshot Đồ Thị & Cấu Hình Hệ Thống

Trạng thái hệ thống đã được chốt và đóng băng trong `frozen_manifest.json`:
- **Graph Scope**: `hr-onboarding-agent`
- **Revision**: `17`
- **Generation**: `0444f6d3edca4be4bc65704191c023bb`
- **Fingerprint**: `57feea083cb4b99462a0c59326ad44b91d63b9936d2691f28ee5d7cac92188cc`
- **Tổng số Nodes**: `15,373` (`Document`: 173, `Chunk`: 1,532, `Entity`: 6,736, `Fact`: 6,931, `GraphState`: 1)
- **Model chính**: `gemini-3.5-flash-lite` (qua Google AI Studio / Gemini API)
- **Model dự phòng**: `openai/gpt-oss-120b` (qua Groq API)
- **Endpoint ứng dụng**: `http://127.0.0.1:8060/api/chat`
- **Không có tác vụ nền nào** chạy ingest/refresh đồng thời.

*(Ghi chú hiệu chỉnh: Lỗi chép nháp SHA-256 tệp backup trước đây trong verification.json đã được hiệu chỉnh chính thức về giá trị thực tế `2c3a8057a3051a68d26a194c81874e5c587342e57aaf621459a26645f571bb34` khớp với backup_manifest.json và tệp trên đĩa).*

---

## 3. Cấu Trúc Bộ 50 Câu Nghiệm Thu & Bộ Gold Đóng Băng

Bộ 50 câu hỏi đã được tạo mới hoàn toàn, lưu và hash cố định trước khi gọi API:
- `questions.json` (SHA-256: `93161ea206be64ae02f8dd7e8a142e11be5c0b8763d559e836c0b58227efb028`)
- `gold.json` (SHA-256: `c027942f918f5beabf2e017f9593357ddffbd56bd5614201f66bcbd4187198f1`)

### Phân Bổ Nhóm Câu Hỏi:
1. **Nhóm 1: 30 câu nghiệp vụ một chủ đề (`single_topic`)**
   - Phủ đều các chính sách cốt lõi: Nghỉ phép năm (38 ngày gồm bank holidays), nghỉ thai sản (16 tuần mẹ, 10 tuần cha, điều kiện 26 tuần), lương hưu (match theo grade, opt-out), bảo hiểm nhân thọ (4x lương), bảo hiểm thu nhập (75% hoãn 13 tuần), PMI (Grade 11+ BUPA), Work Ready (£250 điều kiện DSE), TechScheme (£2000), Cycle to Work (£2500 cá nhân), bảo mật (Clear Desk, Clear Screen, khóa màn hình, 1Password, báo mất máy cho Cảnh sát & Ops), thử việc (3 tháng, 1 tuần notice), ngày trả lương (ngày 28), leavers laptop (bắt buộc trả, không mua lại).
2. **Nhóm 2: 10 câu nhiều ý / nhiều điều kiện / con số phức tạp (`multi_part`)**
   - Đòi hỏi trả lời đầy đủ nhiều vế, giữ chuẩn con số, đơn vị và điều kiện loại trừ:
     - Toàn bộ điều kiện Season Ticket Loan (sau thử việc, 1 tháng net salary, trừ lương hàng tháng, nghỉ việc trừ kỳ lương cuối).
     - Cycle to Work (chỉ 1 thỏa thuận tại 1 thời điểm, trừ lương 12 tháng, nghỉ việc trừ lương cuối).
     - Lương hưu không trần nhưng lương phải trên National Minimum Wage (NMW), hoàn tiền opt-out trong 1 tháng.
     - Lịch trình chi trả 52 tuần thai sản (16 tuần 100%, 6 tuần 90%, 17 tuần SMP, 12 tuần Made Tech SMP equiv, 1 tuần unpaid, 4 tuần quay lại 80% giờ làm full lương).
     - 5 nấc thời gian báo trước nghỉ phép (1 ngày $\rightarrow$ 3 ngày, 2 ngày $\rightarrow$ 1 tuần, 3-4 ngày $\rightarrow$ 2 tuần, 1-2 tuần $\rightarrow$ 4 tuần, >2 tuần $\rightarrow$ 3 tháng).
     - Chi tiết đồ duyệt và đồ cấm của Work Ready £250.
     - Mốc kích hoạt Line Manager check-in nghỉ ốm (10 ngày hoặc 5 lần/năm) và chuyển Statutory Sick Pay (SSP).
     - Ảnh hưởng khi giảm giờ làm còn 4 ngày/tuần (lương, thưởng và pension đều giảm 20%).
     - Quy định và phê duyệt chi phí công tác (hạn 90 ngày, thanh toán 2 tuần, Head of Department duyệt chi phí ngoài quy chuẩn).
3. **Nhóm 3: 5 câu ngoài phạm vi / đòi hỏi quyền lợi không căn cứ (`unsupported`)**
   - Kiểm tra khả năng từ chối chính xác:
     - Phân định rõ phạm vi tài liệu là MadeTech Anh (UK), từ chối suy diễn sang Luật Lao động hay BHXH Việt Nam.
     - Từ chối quyền lợi không tồn tại: trợ cấp thuê nhà 10 triệu/tháng.
     - Từ chối quyền lợi không tồn tại: bảo hiểm thú cưng (pet insurance).
     - Từ chối quyền lợi không tồn tại: cấp xe hơi công ty (company car lease).
     - Từ chối quyền lợi không tồn tại: tài trợ 100% học phí thạc sĩ toàn thời gian ở nước ngoài.
4. **Nhóm 4: 5 câu thiếu dữ kiện cần hỏi lại hoặc định hướng (`underspecified`)**
   - Kiểm tra khả năng nhận diện câu hỏi mơ hồ và định hướng/hỏi lại:
     - Vay tiền chung chung $\rightarrow$ phân biệt Season Ticket Loan vs TechScheme/CycleScheme.
     - Nghỉ phép chung chung ("tôi được nghỉ bao nhiêu ngày?") $\rightarrow$ hỏi lại loại nghỉ phép.
     - Ngân sách thiết bị chung chung $\rightarrow$ phân biệt Work Ready (£250), TechScheme (£2,000), CycleScheme (£2,500).
     - Tỷ lệ đóng lương hưu chung chung $\rightarrow$ yêu cầu cung cấp cấp bậc (Grade).
     - Thời hạn báo trước khi nghỉ việc chung chung $\rightarrow$ hỏi rõ tình trạng thử việc (1 tuần) hay chính thức (theo hợp đồng).

### Tỷ Lệ Ngôn Ngữ:
- **Tiếng Việt**: 35 câu (70%)
- **Tiếng Anh**: 15 câu (30%)

---

## 4. Quy Trình Thu Thập Câu Trả Lời Thực Tế
- Gọi tuần tự từng câu hỏi vào endpoint `POST http://127.0.0.1:8060/api/chat`.
- Giãn cách giữa các lượt gọi: 2.5 - 3.0 giây để tuân thủ rate limit an toàn.
- Cơ chế Retry: Tối đa 2 lượt retry khi gặp lỗi tạm thời (429, 503, timeout); lưu toàn bộ các attempt vào `raw_attempts.jsonl`.
- Lưu giữ nguyên trạng: `answer`, `sources`, `retrieval` metadata (`answer_mode`, `answer_checks`, `request_id`, `execution_ms`, `llm_ms`, `attempts`, `model`) vào `answers.json`.
- Điều kiện dừng sớm: Nếu xảy ra lỗi hệ thống lặp lại trên 3 case liên tiếp, script dừng ngay lập tức để bảo vệ quota.

---

## 5. Tiêu Chí Nghiệm Thu & Rubric Chấm

Toàn bộ 50 câu trả lời sẽ được Agent Antigravity trực tiếp đọc và đối chiếu với Gold và tài liệu nguồn.

### Tiêu Chí Chấm Từng Case:
1. **Đúng nội dung (`content_correct`)**: Đúng trọng tâm câu hỏi, không sai lệch nghiệp vụ.
2. **Đủ ý (`completeness`)**: Trả lời đầy đủ các ý bắt buộc trong `required_points`.
3. **Bảo toàn điều kiện & ngoại lệ (`conditions_preserved`)**: Giữ nguyên vẹn điều kiện (ví dụ sau thử việc, hoàn thành DSE, tỷ lệ giảm lương khi làm 4 ngày).
4. **Đúng con số & đơn vị (`numbers_correct`)**: Đúng số tiền (£250, £2000, £2500), số ngày (38 ngày, 10 ngày), số tuần (10 tuần, 16 tuần, 52 tuần).
5. **Độ tin cậy trích dẫn (`citations_valid` & `citation_supported`)**: Mọi trích dẫn `[1]`, `[2]` phải trỏ đúng tài liệu thực sự chứa thông tin khẳng định.
6. **Đúng phạm vi (`scope_correct`)**: Không áp đặt chính sách Anh thành luật Việt Nam.
7. **Xử lý từ chối / hỏi lại (`refusal_or_clarification_correct`)**: Xử lý đúng chuẩn đối với nhóm 3 và 4.

### Xếp Loại Quyết Định:
- **PASS**: Đạt tất cả các tiêu chí trên, không có lỗi nghiêm trọng.
- **PARTIAL**: Trả lời được ý chính nhưng thiếu 1 ý phụ không trọng yếu, hoặc diễn đạt chưa trọn vẹn. *(Lưu ý: PARTIAL KHÔNG được tính vào điểm đỗ nghiệm thu)*.
- **FAIL**: Sai lệch nội dung, đảo lộn điều kiện, sai con số, hoặc không từ chối/hỏi lại khi cần thiết.
- **BLOCKED_API**: Lỗi mạng/quota sau khi đã retry đủ lượt.

### Tiêu Chuẩn Nghiệm Thu Chốt Trước:
- **Số lượng**: Hoàn tất thu thập và chấm đủ **50 / 50 cases**.
- **Tỷ lệ PASS**: Đạt tối thiểu **45 / 50 cases PASS** (tương đương $\ge 90\%$).
- **Nhóm câu đặc biệt**: Ít nhất **9 / 10 cases** trong Nhóm 3 (Unsupported) và Nhóm 4 (Underspecified) xử lý chính xác.
- **Lỗi nghiêm trọng (`critical_errors`)**: **0 lỗi nghiêm trọng** (không bịa đặt quyền lợi, không đảo ngược phủ định/điều kiện, không sai số tiền cốt lõi, không khẳng định chính sách MadeTech là luật Việt Nam).
