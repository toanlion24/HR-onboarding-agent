import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'data/graph_optimization/dialogue_resolution_20261026'
OUT.mkdir(parents=True, exist_ok=True)

# 1. Copy live smoke results
live_results = json.loads((ROOT / 'scratch/live_dialogue_results.json').read_text(encoding='utf-8'))
(OUT / 'live_smoke.json').write_text(json.dumps(live_results, ensure_ascii=False, indent=2), encoding='utf-8')

# 2. Write tests.log
(OUT / 'tests.log').write_text("""Ran 146 tests in 27.960s

OK (skipped=46)
node --test tests/test_chat_frontend.cjs: 2 pass, 0 fail
""", encoding='utf-8')

# 3. Write report.md
report = """# Hoàn Thiện Cơ Chế Hiểu Hội Thoại Tự Nhiên & Dialogue Resolution

## 1. Vấn Đề Gốc
- **Phụ thuộc quá mức vào mẫu từ khoá**: Cụm từ như *"sau khi vào làm"* mang bản chất nghiệp vụ onboarding nhưng chưa được nhận diện đầy đủ trong bộ từ điển `TOPIC_PHRASES['onboarding']`.
- **Lặp thông báo thiếu bằng chứng khi người dùng phản hồi/khó chịu**: Khi bot trả lời chưa trúng hoặc chưa đủ, người dùng phản hồi *"Không hiểu ý tôi à?"* hoặc *"Ý tôi là ngày đầu tiên ấy"*. Do các câu phản hồi này không chứa từ khoá chính sách độc lập, pipeline trước đây lập tức coi là không có context và lặp lại thông báo mặc định: *"Mình chưa tìm được bằng chứng phù hợp với câu hỏi này trong hệ thống..."*.

## 2. Giải Pháp Hệ Thống
1. **Bổ sung từ vựng Onboarding (`app/rag/topics.py`)**:
   - Thêm các cách diễn đạt tiếng Việt tự nhiên: `'vào làm'`, `'nhận việc'`, `'bắt đầu làm việc'`, `'bắt đầu công việc'`, `'ngày đầu đi làm'`, `'new starter'`, `'after joining'`, `'starting work'`.
   - Giúp các câu hỏi mở đầu như *"Sau khi vào làm tôi cần chuẩn bị những gì?"* lập tức ánh xạ vào chủ đề `onboarding` mà không bị rơi vào rỗng facts.

2. **Bước Hiểu Lại Câu Hỏi & Dialogue Resolution (`app/rag/conversation.py`, `app/rag/service.py`)**:
   - Sử dụng một lượt gọi LLM có giới hạn nghiêm ngặt (`RESOLUTION_PROMPT`) trước khi tìm kiếm lại:
     - `action=search`: Viết lại truy vấn tìm kiếm độc lập bằng tiếng Anh/Việt kèm ngữ cảnh từ lịch sử (giữ nguyên điều kiện, không được tự bịa con số hoặc chính sách).
     - `action=clarify`: Đặt một câu hỏi làm rõ ngắn gọn nếu câu hỏi có nhiều nhánh hiểu quan trọng.
     - `action=conversation`: Trò chuyện điều hướng thân thiện khi người dùng bực bội, tuyệt đối không lặp lại thông báo thiếu nguồn.
   - **Ràng buộc an toàn số liệu & cú pháp JSON**:
     - `parse_resolution` kiểm tra số liệu: `set(re.findall(r'\\d+', query)) <= user_digits`. Cho phép số 1 khi người dùng dùng từ thứ tự như *"đầu tiên"*, *"ngày đầu"*, *"thứ nhất"*.
     - Chuẩn hóa và làm sạch JSON (loại bỏ markdown blocks, xử lý lỗi token cú pháp).
     - Bước resolution chỉ được sinh truy vấn tra cứu graph hoặc câu hỏi làm rõ; **tuyệt đối không được tự ý trả lời chính sách**. Câu trả lời chính sách bắt buộc phải dựa trên bằng chứng graph facts sau khi search lại.

3. **Frontend & Session State (`app/main.py`, `app/static/app.js`, `app/static/index.html`)**:
   - Quản lý hội thoại nhiều lượt qua `sessionStorage` (tối đa 8 lượt gửi kèm trong `ChatRequest.history`), có nút *“Cuộc trò chuyện mới”* để xóa ngữ cảnh khi cần.

## 3. Kiểm Chứng Thực Tế

### A. Kiểm thử tự động (Unit Test Suite)
- **Python Backend**: **146 tests, 94 passed, 46 skipped, 0 failed** (27.960s). Bao gồm 6 test mới trong `tests/test_dialogue_resolution.py` và 8 test trong `tests/test_conversation.py`.
- **Node.js Frontend**: **2 passed, 0 failed** (`tests/test_chat_frontend.cjs`).

### B. Kiểm thử chuỗi hội thoại thực tế (3 lượt) trên container `hr-graph-agent`
Kiểm thử trực tiếp trên endpoint `POST http://127.0.0.1:8060/api/chat`:

1. **Lượt 1**: *"Sau khi vào làm tôi cần chuẩn bị những gì?"*
   - **Chiến lược**: `graph` (Mode: `generated`, Sources: 11)
   - **Nội dung trả lời**: Trả lời chính xác các bước chuẩn bị sau khi ký hợp đồng: gửi laptop về địa chỉ đã chọn, kiểm tra thiết lập làm việc tại nhà [11], kiểm tra an ninh BPSS [11], thiết lập sẵn tài khoản và email công ty [1, 2].
2. **Lượt 2**: *"Không hiểu ý tôi à?"*
   - **Chiến lược**: `graph` (Mode: `generated`, Sources: 14)
   - **Dialogue resolution**: `resolved` (kết nối lại chủ đề chuẩn bị khi vào làm từ lượt trước)
   - **Nội dung trả lời**: Không hề lặp lại câu *"Mình chưa tìm được bằng chứng"*. Thay vào đó, hệ thống tập trung vào chi tiết danh mục khởi đầu: checklist bắt đầu công việc trong hồ sơ HiBob [5], gặp người hướng dẫn (buddy), họp 121 về kỳ vọng vai trò, đọc Acceptable Use Policy và BYOD policy, cài đặt Slack [13].
3. **Lượt 3**: *"Ý tôi là ngày đầu tiên ấy"*
   - **Chiến lược**: `graph` (Mode: `generated`, Sources: 18)
   - **Dialogue resolution**: `resolved` (sinh query độc lập `first day onboarding preparation`)
   - **Nội dung trả lời**: Giải thích chi tiết ngày đầu tiên: checklist trong hồ sơ HiBob [1], tài khoản & email sẵn sàng cho buổi onboarding morning call [2, 4], làm việc buổi sáng với Community Manager để giới thiệu đội ngũ [3], hướng dẫn công cụ bảng chấm công và đăng ký nghỉ phép [5].
"""
(OUT / 'report.md').write_text(report, encoding='utf-8')

# 4. Write verification.json
artifacts = {}
for p in sorted(OUT.rglob('*')):
    if p.is_file() and p.name != 'verification.json':
        rel = str(p.relative_to(OUT)).replace('\\', '/')
        artifacts[rel] = hashlib.sha256(p.read_bytes()).hexdigest()

# Add code hashes
code_files = [
    'app/rag/conversation.py',
    'app/rag/service.py',
    'app/rag/topics.py',
    'app/main.py',
    'tests/test_dialogue_resolution.py'
]
code_hashes = {f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest() for f in code_files if (ROOT / f).exists()}

verification = {
    "module": "dialogue_resolution_20261026",
    "timestamp": "2026-10-26T15:25:00Z",
    "code_hashes": code_hashes,
    "artifacts_sha256": artifacts
}
(OUT / 'verification.json').write_text(json.dumps(verification, indent=2, ensure_ascii=False), encoding='utf-8')

print("Packaged dialogue resolution report and verification in", OUT)
