# Bộ validation theo module cho HR Graph Assistant

Dùng [danh mục ca kiểm tra](validation-module-cases.json) cùng các fixture hiện có trong `tests/fixtures/`. Danh mục có 86 ca cho 19 nhóm module, từ đọc tài liệu, graph và retrieval đến chat, giao diện, vận hành và đánh giá. Mỗi ca có ID, bước thực hiện và kết quả kỳ vọng. Trường `existing_tests` chỉ ra bộ test liên quan. Anti cần kiểm tra assertion thực tế trước khi dùng một test có sẵn làm bằng chứng cho một case ID.

## Prompt giao cho Anti

> Chạy bộ HR Graph Module Validation trong `docs/validation-module-cases.json` theo tài liệu này. Trước hết ghi lại môi trường và băm mã nguồn, fixture, corpus. Sau đó chạy test hiện có, thực hiện các ca bổ sung bằng fixture tổng hợp và chạy benchmark end-to-end trên instance thử nghiệm. Chấm từng case ID, từng claim của các câu benchmark và ghi đường dẫn bằng chứng. Nếu thiếu dependency, ghi BLOCKED cho ca đó và tiếp tục phần độc lập. Báo kết quả bản hiện tại trước khi thay đổi mã. Giữ nguyên đáp án kỳ vọng, tiêu chí, dữ liệu nguồn và cấu hình ngoài môi trường thử nghiệm. Kết quả cần có báo cáo theo module, bảng điểm claim, các lỗi có thể tái hiện và danh sách ca còn bị chặn.

## Chuẩn bị

- Chạy từ thư mục gốc của repo. Ghi commit và fingerprint các file runtime thực tế, bao gồm file sửa hoặc chưa được Git theo dõi. Lưu phiên bản Python, Node, Neo4j, model/revision của embedding, model cấu hình và model thực tế trả lời, các flag, graph scope/generation/revision, index build ID, ngày `as_of` và hash của fixture/corpus. Loại khóa API, thông tin đăng nhập và dữ liệu cá nhân khỏi artifact.
- Dùng cơ sở dữ liệu, scope, dữ liệu và chỉ mục riêng cho test ingest, approval, restart, fault injection và cạnh tranh ghi. Tạo trước thư mục dữ liệu, tài liệu và index rồi kiểm tra giá trị thực tế trong `Settings`, vì đường dẫn không tồn tại có thể rơi về thư mục của repo. Ghi snapshot hoặc fingerprint trước/sau đối với ca đòi hỏi kiểm tra thay đổi trạng thái.
- Dùng mock encoder/provider/đồng hồ cho ca hợp đồng và lỗi chủ động. Chạy encoder thật và Neo4j thật cho các ca phụ thuộc ranking, Cypher hoặc transaction. Bằng chứng mock và bằng chứng tích hợp được ghi theo đúng lớp thực thi.
- Chốt bộ ca, tiêu chí và snapshot trước khi chạy. Với holdout mới, lưu câu hỏi, đáp án kỳ vọng, trích đoạn nguồn, đường dẫn và hash của nguồn trước khi xem câu trả lời. Giữ holdout mới thành một kết quả riêng.
- Lệnh kiểm thử bên dưới dùng PowerShell. Đặt `$runDir` là một thư mục mới có quyền ghi và `$testBaseUrl` là URL của ứng dụng thử nghiệm. Các lệnh ở mỗi giai đoạn chạy theo thứ tự.

## Trình tự chạy

### 1. Test cục bộ và đối chiếu độ phủ

```powershell
$runDir = Join-Path ([System.IO.Path]::GetTempPath()) ("hr-validation-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $runDir | Out-Null
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = "1"
$env:RUN_NEO4J_TESTS = "0"
$previousIndexDir = $env:GRAPH_SEMANTIC_INDEX_DIR
$previousAutoRecover = $env:AUTO_RECOVER_INDEX
$env:GRAPH_SEMANTIC_INDEX_DIR = (New-Item -ItemType Directory -Path (Join-Path $runDir "unit-index")).FullName
$env:AUTO_RECOVER_INDEX = "false"
try {
  python -m pytest -q -rs -p no:cacheprovider --ignore=tests/test_graph_bfs_integration.py --junitxml (Join-Path $runDir "pytest-unit.xml")
  $unitExitCode = $LASTEXITCODE
} finally {
  $env:GRAPH_SEMANTIC_INDEX_DIR = $previousIndexDir
  $env:AUTO_RECOVER_INDEX = $previousAutoRecover
}
node --test tests/test_chat_frontend.cjs
$frontendExitCode = $LASTEXITCODE
```

Lưu lệnh, exit code và log của từng bước. Một test có thể hỗ trợ nhiều ca, nhưng chỉ gắn PASS khi assertion hoặc probe xác minh đủ kết quả kỳ vọng của ca. Với ca chưa có test, chạy trực tiếp qua API thử, TestClient, mock hoặc fixture tổng hợp. Nếu cần mã kiểm tra mới, lưu probe trong `$runDir` để có thể chạy lại.

### 2. Neo4j tích hợp và fault injection

Chạy các ca ghi trên DB thử riêng. Cấu hình `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD`, `NEO4J_DATABASE` và xác minh connectivity trước khi đặt `RUN_NEO4J_TESTS=1`. Với suite BFS, cấu hình đủ `NEO4J_BFS_TEST_URI`, `NEO4J_BFS_TEST_USER`, `NEO4J_BFS_TEST_PASSWORD`, `NEO4J_BFS_TEST_DATABASE`.

```powershell
$env:RUN_NEO4J_TESTS = "1"
python -m pytest -q -rs -p no:cacheprovider tests/test_graph.py tests/test_graph_bfs_integration.py --junitxml (Join-Path $runDir "pytest-neo4j.xml")
$env:RUN_NEO4J_TESTS = "0"
```

Suite `tests/test_production_deployment.py` khóa vào snapshot triển khai lịch sử có revision cụ thể. Đánh giá OPS bằng smoke test trên bản thử hiện tại. Các ca gắn file này cần bằng chứng theo điều kiện của ca hiện tại, hoặc ghi BLOCKED nếu không có dependency/snapshot phù hợp.

### 3. Retrieval và thu 113 câu từ API thật

Bốn fixture gồm 30 gold, 30 retrieval holdout, 43 extended và 10 optimization holdout. Kiểm tra 113 ID duy nhất, 98 ca có đáp án trong nguồn và 15 ca ngoài phạm vi. Chạy smoke với `--limit 8` và file output riêng trước. Dùng lệnh dưới đây cho lượt đầy đủ, sau khi kiểm tra URL và ngân sách gọi model của môi trường thử.

```powershell
$fixtureArgs = @(
  "--fixture", "tests/fixtures/graph_retrieval_gold.json",
  "--fixture", "tests/fixtures/graph_retrieval_holdout.json",
  "--fixture", "tests/fixtures/extended_benchmark.json",
  "--fixture", "tests/fixtures/graph_optimization_holdout.json"
)
python -m scripts.evaluate_graph_answers --base-url $testBaseUrl --output (Join-Path $runDir "answers-113.json") --workers 1 @fixtureArgs
```

Kiểm tra `status`, `cases`, `failures` và ID thiếu trong JSON, vì exit code của lệnh chưa đủ để chứng minh đã thu đủ 113 câu. Ghi trực tiếp response và trace đã loại dữ liệu nhạy cảm. Với mỗi ca có nguồn, lưu gold document/quote, vị trí đầu tiên của nguồn trong top-k, fact hoặc passage dùng được, context thực tế và câu trả lời. Dùng trace của chính lượt chat để phân tích chat. Nếu chạy `/api/graph/search` riêng, ghi đây là kết quả của endpoint đó và giữ mẫu số riêng.

### 4. Chấm câu trả lời

Chỉ định model chấm độc lập trước khi chạy và ghi tên model/phiên bản thực tế. Với luồng thông thường, Anti có thể dùng chính phiên review của mình để chấm từng câu nếu biết được model thực chạy và lưu được bằng chứng. Nếu không xác định được model, ghi `judge_model: unknown` và ghi rõ phương thức review. Tuỳ chọn `--gemini-judge` dùng `LLM_MODEL` của ứng dụng. Chỉ dùng điểm từ chế độ đó như một phép so sánh bổ sung nếu model cũng là bên sinh câu trả lời.

Dữ liệu chấm cho một ca gồm câu hỏi, loại ca, đáp án chuẩn, trích đoạn thấy trong tài liệu nguồn, câu trả lời, danh sách citation và evidence có ID tương ứng. Yêu cầu người chấm trả về từng claim và ghi đúng bằng chứng hỗ trợ hoặc phản bác. Với claim không tìm được bằng chứng, ghi thiếu căn cứ. Xem lại tất cả lỗi nghiêm trọng và tối thiểu 12 ca lấy mẫu phân tầng theo EN/VI, ca có/không có đáp án và các nguồn chính. Lưu sai khác nếu có lượt chấm thứ hai. Câu ngoài phạm vi có thể được tính đạt khi bot từ chối hoặc hỏi làm rõ phù hợp, tuỳ hành vi kỳ vọng đã chốt trước.

## Quy tắc chấm

### Điểm theo module

| Trạng thái | Khi nào dùng |
| --- | --- |
| PASS | Kỳ vọng đạt đầy đủ, có bằng chứng đúng lớp kiểm thử |
| FAIL | Có kết quả thực tế vi phạm kỳ vọng |
| BLOCKED | Thiếu dependency, môi trường hoặc dữ liệu cần để xác minh |
| NOT_RUN | Ca chưa được thực hiện, kèm lý do |

Hai nhãn `critical` và `contract` được chấm PASS/FAIL theo kỳ vọng. Ca `quality` phải ghi thêm mẫu số và thước đo áp dụng. Với ca chất lượng yêu cầu thu hoặc đo, PASS nghĩa là đã thực hiện phép đo đủ điều kiện. Nếu ca có ngưỡng cụ thể trong danh mục, dùng ngưỡng đó để ra kết quả.

- Điểm module trên số ca đã kiểm chứng = `PASS / (PASS + FAIL)`.
- Độ phủ thực thi = `(PASS + FAIL) / tổng ca`. Nếu chưa có ca đã kiểm chứng, điểm module là N/A.
- Đề xuất cho pilot: mọi ca critical phải PASS, không có lỗi trả lời nghiêm trọng và các module bắt buộc có độ phủ đầy đủ. Ngưỡng định lượng dưới đây là đề xuất nghiệm thu lần đầu. Ghi riêng kết quả thực tế để người dùng chọn ngưỡng chính thức.

### Chất lượng end-to-end

| Chỉ số | Công thức | Mốc đề xuất |
| --- | --- | --- |
| Thu hồi nguồn @10 | Số câu supported có nguồn gold trong top 10 / số câu supported có kết quả retrieval | ≥ 90% |
| Thu hồi bằng chứng @10 | Số câu supported có đoạn đủ hỗ trợ đáp án trong top 10 / số câu supported có kết quả retrieval | ≥ 85% |
| MRR nguồn | Trung bình nghịch đảo thứ hạng nguồn gold, 0 khi không tìm thấy | Báo cáo @10 |
| Đúng và đầy đủ | Ca supported có mọi claim bắt buộc đúng, đủ điều kiện / ca supported đã chấm | ≥ 90% |
| Từ chối nhầm | Ca supported bị từ chối dù nguồn có đáp án / ca supported đã chấm | ≤ 5% |
| Xử lý đúng ngoài phạm vi | Ca unsupported xử lý đúng kỳ vọng / ca unsupported đã chấm | 100% |
| Citation hợp lệ về cú pháp | Số lượt dẫn chiếu trỏ tới ID có trong response / tổng lượt dẫn chiếu | 100% |
| Citation đúng ngữ nghĩa | Số cặp claim–citation được bằng chứng hỗ trợ / tổng cặp đã chấm | ≥ 95% |
| Lỗi nghiêm trọng | Ca trả lời sai quyền lợi, số tiền, điều kiện đủ, thời hạn hoặc bước thực hiện có tác động đáng kể | 0 |

Ghi số câu API trả lời, truy xuất thành công và chấm thành công bên cạnh mọi tỷ lệ. Ca API lỗi được báo riêng, kèm số lần thử, và không tính thành từ chối hoặc trả lời sai. Với số liệu vào nhiều lần chạy, dùng một kết quả cuối cho mỗi ID và báo first-attempt success riêng để tránh che lỗi do retry. Báo EN/VI, fixture và chủ đề riêng cùng mẫu số. Tách check ID citation, claim thiếu citation và citation sai ngữ nghĩa.

Phân loại từng câu thành `correct`, `partial`, `incorrect`, `false_abstention`, `correct_abstention` hoặc `correct_clarification`. Ghi cờ `critical_error` riêng. Phân loại nguyên nhân dựa theo bằng chứng theo thứ tự nguồn có tồn tại, ingest/index có nguồn, retrieval có đúng evidence, context có giữ evidence, câu trả lời có theo evidence, citation có trỏ đúng. Nếu chưa kiểm chứng được một bước, ghi `unknown`.

## Artifact Anti cần bàn giao

- `report.md` gồm môi trường, tổng hợp theo module, kết quả benchmark theo nhóm, ca critical fail/blocked, và các bước tái hiện cho phát hiện ảnh hưởng pilot.
- `module-results.jsonl` có đúng một dòng cuối cho mỗi ID trong danh mục. Các trường tối thiểu gồm `case_id`, `status`, `layer` (unit/contract/integration/e2e/browser), `expected`, `observed`, `evidence_path`, `duration_ms` và `blocker` nếu có.
- `benchmark-verdicts.jsonl` có `case_id`, `answer_provider`, `answer_model`, `judge_model`, `label`, `critical_error`, `claims` và `root_cause`. Mỗi claim có nội dung, trạng thái, citation IDs và evidence nguồn đối chiếu.
- `run-manifest.json` cùng log, JUnit, raw responses, trace, probe, fingerprint và fixture hash. Dùng đường dẫn tương đối trong báo cáo để có thể chuyển trọn thư mục kết quả cho người review.

