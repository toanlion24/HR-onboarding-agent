# Rà soát triển khai multi-hop — 27/10/2026

Kết luận: đã có các thành phần planner, coordinator, citation registry và nhánh service. Chưa đủ điều kiện nghiệm thu hoặc dùng các tỷ lệ benchmark hiện tại để khẳng định chất lượng cải thiện. Không cần dựng lại graph; cần sửa các điểm dưới đây trong phạm vi tính năng mới.

Lượt này chỉ đọc code/artifact, chạy suite và probe bằng mock. Không triển khai code ứng dụng, không sửa .env, tài liệu hoặc Neo4j, không chạy lại batch LLM. Các file mới chỉ nằm trong thư mục review này. Không có snapshot trước/sau nên báo cáo không chứng nhận độc lập lịch sử graph đã được Antigravity giữ nguyên.

## Kiểm thử thực sự chạy

- Toàn suite: `python -m unittest discover -s tests -q`: 163 tests, 117 pass, 46 skip, 0 fail; thời gian 27,722 giây.
- Multi-hop: `python -m unittest discover -s tests -p test_multihop_unit.py -v`: 17 pass, 0 skip, 0 fail.
- Python runtime dùng dependency của dự án qua `.graph-test-deps`. Lần thử trước khi thêm đường dẫn dependency không import được `openai`; đó là lỗi cấu hình môi trường chạy thử, không tính là lỗi ứng dụng.
- Các dòng “Live answer”, lỗi extraction, retry gateway trong suite thuộc các test mô phỏng; không dùng chúng làm kết quả đánh giá live.
- Probe bổ sung: `probes.py`, kết quả đầy đủ `probe_results.json`. Probe in quan sát thực tế, không phải bộ tests với assertion chứng nhận tính năng đạt.

## F1 — P1: Yêu cầu chưa được trả lời vẫn bị coi là đã tìm đủ bằng chứng

Vị trí: `app/rag/multihop.py:128`, phần gán `requirement_status` ở cuối `execute`.

Coordinator coi danh sách facts không rỗng là đủ để không mở rộng và gán trạng thái `found`. Chưa có bước kiểm tra fact có trả lời đúng phần được hỏi. Một fact về điều kiện thử việc trả về cho query người phê duyệt cũng làm `approval=found`, `missing_requirements=[]`. Probe đã tái hiện bằng cùng một nguồn chỉ nêu điều kiện cho cả hai requirements.

Dependency lấy mọi target_node và qualifier ngắn từ nguồn trước rồi nối query; chưa phân biệt đầu mối đủ đặc thù với người/vai trò hoặc điều kiện không liên quan. Dependency rỗng bằng chứng cũng không chặn việc chạy nhánh phụ thuộc. Vì vậy không nên diễn giải `iterative` thành đã có chuỗi suy luận được kiểm chứng.

Cách sửa: chọn evidence theo requirement trước khi quyết định mở rộng; tách `candidates_found`, `evidence_selected`, `missing` và trạng thái ngữ nghĩa chưa xác minh. Chỉ dùng cầu nối có provenance và có vai trò rõ trong yêu cầu phụ thuộc. Sau context trimming phải cập nhật coverage từ evidence cuối cùng. Không dùng lexical coverage làm chứng minh entailment.

## F2 — P1: Giới hạn context và phân bổ cho requirements không được thực thi

Vị trí: `app/rag/evidence_selection.py:296`, `:310`, `:311`, `:334`.

- `select_passages` chủ yếu dùng để ưu tiên thứ tự; các chunk còn lại vẫn có thể được thêm.
- Ước lượng budget chỉ tính chunk context và evidence, bỏ metadata, qualifiers, triple và nhãn citation.
- Chunk đầu được nhận ngay cả khi vượt budget vì điều kiện có `and admitted_facts`.
- Không kiểm tra cap sau khi render block thật.
- `fair_share` không chặn requirement đầu chiếm toàn bộ context.

Probe: `max_chars=1000`, output dài **2271 ký tự**; nguồn loan.md được giữ nhưng nguồn probation.md bị loại. Điều này làm tăng token/latency và có thể làm mất phần phụ của câu hỏi.

Cách sửa: đóng gói bằng độ dài block thực tế, giữ điều kiện nguyên vẹn, không nhận block quá cỡ, phân bổ lượt đầu cho từng requirement rồi mới phân bổ phần dư. Citation chỉ finalize trên nguồn cuối cùng. Thêm assertion `len(context) <= max_chars` và test giữ được nguồn của từng requirement khi tổng ngân sách đủ.

## F3 — P1: Benchmark dùng gold không khớp tài liệu hiện có

Vị trí: `data/graph_optimization/multihop_20261027/benchmark_cases.json`.

**Cả 30 case đều có ít nhất một reference_docs không tồn tại** trong corpus hiện tại. Đường dẫn ví dụ: annual_leave.md, work_ready_allowance.md, season_ticket.md, cyclescheme.md. Script không kiểm tra reference_docs trước khi chạy.

Đáp án sai độc lập với đường dẫn:

- bench_06/11/25 kỳ vọng Work Ready £200; `data/documents/benefits/work_ready.md` ghi £250 và có điều kiện DSE.
- bench_09 kỳ vọng Season Ticket Loan tối đa £2.500; nguồn `season_ticket_loan.md` ghi tối đa một tháng lương thực nhận, không phải con số cố định £2.500.
- bench_08 ghi ví dụ £1.000/£2.000; `cycle_to_work_scheme.md` ghi £2.500.

Cách sửa: gắn expected claims với passage nguyên văn, citation/version/hash nguồn; validator phải từ chối gold thiếu file hoặc thiếu đoạn tham chiếu. Rà lại đủ 30 case trước khi dùng số liệu cũ làm kết luận. Không chỉnh gold theo câu trả lời model.

## F4 — P1: Bộ chấm có false positive và chưa đánh giá hành vi đầy đủ

Vị trí: `scripts/evaluate_multihop_benchmark.py:25`, `:58`, `:62`.

- Claim có thể được tính đúng chỉ vì ba token đầu xuất hiện, bỏ suffix chứa điều kiện và bỏ phủ định. Probe: câu trả lời nói **không cung cấp** 25 ngày vẫn nhận coverage 100% cho claim cung cấp 25 ngày và điều kiện ngày lễ.
- `bool(citations) and not answer_checks` cho `[999]` hợp lệ khi response không có nguồn và không có answer_checks. Probe đã tái hiện.
- Behavior mặc định đúng; chỉ kiểm tra một số từ khóa cho `partial`. Không đánh giá độc lập answer/clarify/abstain.
- Forbidden phrase chính xác không phát hiện các diễn đạt tương đương. Không tìm thấy forbidden phrase chưa chứng minh câu trả lời không bịa.

Candidate lưu 20 case (bench_01..20); **chưa chạy nhóm partial_missing_evidence và negative/distractor ở cuối bộ**. Vì vậy “100% behavior accuracy” không chứng minh xử lý thiếu nguồn tốt. Baseline lưu 25 attempts, 21 success và 4 error. Chỉ so sánh paired 20 case thì proxy coverage vẫn là 35%→45% nhưng gold và grader chưa hợp lệ nên chưa thể coi đó là mức cải thiện chất lượng. Latency trung bình paired là 2,149→2,897 giây; chưa có p95 hoặc bằng chứng SLA.

Cách sửa: validate citation theo sources/context registry, đánh giá claim theo nội dung và điều kiện/ngoại lệ, rà người chấm các case trọng yếu; báo denominator riêng từng hành vi và nhóm, tách API failure khỏi lỗi nội dung. Bỏ kết luận “tuyệt đối an toàn”.

## F5 — P2: Retry vượt budget toàn request và làm mất dấu lần thử trước

Vị trí: `app/rag/service.py:443`, `app/rag/multihop.py:47`.

Generation đổi thì service tạo coordinator mới, reset search budget và deadline. Probe đặt max_search_calls=4 nhưng thực tế gọi **8 search**, trace chỉ báo 4. Nếu generation lại đổi lần thứ hai thì exception không được xử lý tại nhánh này. Deadline mặc định 30 giây chỉ chặn bắt đầu search mới, không bao phủ planner/generation hoặc ngắt query đang chạy. `as_of` được lưu trong coordinator nhưng không truyền vào search hiện tại.

Cách sửa: shared budget/deadline/as_of ở cấp request; retry trừ ngân sách đã dùng, cộng trace các attempt, xử lý thay đổi lần hai có kiểm soát. Truyền remaining time vào lớp DB/gateway phù hợp với API hiện tại.

## F6 — P2: Lỗi đọc trạng thái graph bị nuốt làm tắt kiểm tra snapshot

Vị trí: `app/rag/service.py:428` và `app/rag/multihop.py:166`.

Hàm đọc state bắt mọi Exception rồi trả `{}`. Nếu lần đọc đầu lỗi, initial generation rỗng khiến kiểm tra nhất quán không còn hiệu lực; pipeline vẫn tiếp tục. Probe trả response graph bình thường với generation=null khi state luôn lỗi. Đối chiếu chỉ generation, không kiểm tra state đầy đủ/ready hoặc revision.

Cách sửa: state không hợp lệ phải fail có kiểm soát; không gộp bằng chứng khi chưa xác định được snapshot. Kiểm tra và giữ generation/revision hợp lệ cho toàn bundle.

## F7 — P2: Bật tính năng làm đổi cả đường truy xuất câu đơn giản

Vị trí: `app/rag/service.py:124`, `:434`; legacy có adjacent_facts ở `:171`.

Heuristic direct bỏ planner nhưng không quay lại luồng retrieval cũ: giảm limit từ mặc định 15 xuống 8, bỏ adjacent_facts và thay context/fallback. Probe cùng câu đơn: flag off gọi adjacent_facts một lần; flag on không gọi và dùng search limit 8. Đây là khác biệt hành vi đã xác minh; chưa đo được mức giảm chất lượng thực tế trên corpus từ riêng probe này.

Cách sửa: tách hàm legacy dùng chung và chuyển câu đơn/planner fallback về đó, hoặc chủ động chấp nhận đổi luồng rồi có regression chứng minh không mất điều kiện. Không mô tả “giữ nguyên đường đi cũ” chỉ vì không gọi planner.

## Điểm phụ

- parse_plan validate dependency không phân biệt hoa/thường nhưng lưu ID gốc; `R1` và depends_on `r1` được nhận song coordinator lookup không thấy. Probe lưu lại query không nhận clue. Chuẩn hóa ID nhất quán.
- CitationRegistry.to_sources bỏ title và metadata so với _graph_source; frontend hiện đọc source.title nên có thể hiện `undefined`. Tái sử dụng serializer source hoặc giữ contract đầy đủ.
- Báo cáo gọi test prompt injection là chứng minh miễn nhiễm trong khi test chỉ assert hai chuỗi có trong prompt. Giữ nhãn đó là kiểm tra cấu hình prompt; chưa phải kiểm chứng chống injection bằng model.
- Hướng rollback bằng git checkout trong báo cáo không phù hợp working tree hiện tại có app/rag chưa track và nhiều thay đổi trước đó. Dùng snapshot/patch đúng phạm vi; không thực thi lệnh rollback đó một cách máy móc.
- docker compose restart không nạp lại giá trị từ env_file đã sửa. Nếu thay flag trong .env cần recreate service theo workflow triển khai hiện tại; lượt review này không làm thao tác đó.

## Thứ tự khắc phục và điểm dừng

1. Sửa F1/F2 và thêm tests tái hiện: coverage sai, source thứ hai bị mất, context vượt cap.
2. Sửa F5/F6/F7: budget/deadline/state và giữ đường đi câu đơn.
3. Sửa gold và grader F3/F4, hạ các kết luận quá mức trong báo cáo.
4. Chạy regression một lần; sau đó chạy smoke và paired benchmark trên bộ đã sửa khi API cho phép. Rà nội dung các case điều kiện/thẩm quyền/thiếu nguồn.

Không yêu cầu re-index graph, xây lại ontology, thêm GoT hoặc mở rộng traversal trong vòng sửa này. Kết quả cần là các lỗi trên đã đóng bằng test và có benchmark hợp lệ, không cần theo đuổi độ chính xác tuyệt đối.
