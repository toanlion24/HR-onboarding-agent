# Sửa context và fallback — code local

Đã sửa cơ chế chung, chưa restart/deploy ứng dụng và chưa chạy lại model.
Graph chính vẫn revision 17; tài liệu nguồn không đổi. Không ghi Neo4j, không gọi API LLM.

## Thay đổi

- Dùng chung bộ chọn evidence cho context và fallback: từ vựng chủ đề, facet được hỏi,
  độ phủ ý mới và khử trùng lặp. Đây là heuristic lexical, không phải chứng minh entailment.
- Fallback chọn tối đa 8 đoạn/7.000 ký tự, không cố định hai đoạn. Không cắt giữa đoạn;
  giữ heading, danh sách và lead-in điều kiện cùng quote. ID citation vẫn theo sources gốc.
- Context gom cùng tài liệu/version/chunk, giữ evidence/qualifiers và toàn văn chunk một lần;
  giới hạn 20.000 ký tự, ghi rõ citation nào bị loại vì budget hoặc không liên quan.
- Có bước đọc tối đa 6 chunk liền kề từ tài liệu/version đã khớp. Chỉ đọc chunk/fact approved,
  chưa đến ngày hiệu lực bị loại, fact quarantined bị loại; không tạo triple hay sửa graph.
  Các fact đọc thêm được nối cuối sources để không đổi ID đã có.
- Khi không có context phù hợp với đối tượng được hỏi, trả thông báo chưa đủ căn cứ trước khi
  gọi model; không dùng chính sách gần chủ đề để thay câu trả lời.
- `retrieval.answer_trace` lưu output model trước gate (chưa xác minh), gate reasons,
  lý do fallback, thông tin chọn context và các đoạn fallback. Không ghi raw provider headers,
  không log secrets và không thêm nội dung debug vào giao diện chat.
- Không nới kiểm tra số liệu, đơn vị, tiền tệ hoặc citation.

## Kiểm chứng

- Toàn bộ unit suite: **132 test, 86 đạt, 46 skipped, 0 lỗi**. Không gọi skipped là passed.
- 8 test mới kiểm tra nhiều ý, điều kiện/list, topic mismatch, citation/dedup/version,
  budget, đọc neighbour có giới hạn và trace trước gate.
- Replay bộ 50 retrieval đã lưu, không gọi model. Median context trên các case vẫn được giữ
  giảm từ 19.889 xuống 10.592 ký tự, dù đã bổ sung neighbour khi cần.
- 5 case được chạy qua service với output model giả lập sai citation để buộc fallback:

| Case | Quan sát |
|---|---|
| Railcard/notice | Quote có câu không được expense railcard trong notice period |
| Work Ready examples | Có eligible examples, ineligible examples và prerequisite DSE; chunk bị thiếu được đọc từ Neo4j |
| Flexible Working pay/pension | Có salary/bonus giảm 20% cùng phần employee/employer pension |
| Housing | Không gọi model với context lạc đề, trả chưa đủ căn cứ |
| Tuition | Không trích anti-bribery, trả chưa đủ căn cứ |

Các kiểm tra trên xác nhận có đoạn nguồn và hành vi code; **không phải 5 câu trả lời model mới
đạt ngữ nghĩa**, cũng không tạo ra điểm nghiệm thu 50 câu mới.

## Bằng chứng

- [before.json](before.json), [after.json](after.json): replay trước–sau 50 case.
- [pipeline_replay.json](pipeline_replay.json): service replay với model mock và nguồn Neo4j chỉ đọc.
- [tests.log](tests.log), [summary.json](summary.json), [verification.json](verification.json).

## Giới hạn và triển khai

Từ vựng/facet coverage không thể bảo đảm phát hiện mọi đối tượng hoặc mọi điều kiện bị thiếu.
Neighbour chỉ mở rộng một chunk theo mỗi hướng, có giới hạn tổng; không thay thế retrieval
đầy đủ và không truy cập tài liệu/version chưa duyệt. Excerpt giữ tiếng Anh của nguồn.
Budget có thể bỏ nguyên một chunk quá dài; trace ghi rõ thay vì âm thầm cắt điều kiện.

Lượt này dừng ở code local. Container hiện không bật hot reload nên cần restart service
`hr-agent` trong lượt triển khai để nhận code mới. Không cần reindex hoặc sửa graph.
Điểm nghiệm thu trước vẫn giữ nguyên cho đến khi có lượt chạy model thật mới.
