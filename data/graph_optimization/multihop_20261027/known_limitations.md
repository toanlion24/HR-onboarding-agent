# Giới hạn Đã biết (Known Limitations) — Multi-hop Retrieval

Hồ sơ ghi nhận các giới hạn kỹ thuật và phạm vi hoạt động của hệ thống multi-hop retrieval trong phiên bản hiện hành.

---

## 1. Bản chất suy luận và mô hình đồ thị (Inference vs Traversal)
- **Không có cạnh bắc cầu sẵn trong Ontology**: Neo4j hiện tại không lưu các cạnh nghiệp vụ liên-chính sách dạng `(:Policy)-[:PREREQUISITE_OF]->(:Policy)`. Multi-hop được giải quyết ở tầng **Agent điều phối (Sub-query Decomposition & Iterative Retrieval)** bằng cách truy xuất theo từng requirement và chuyển tiếp đầu mối ngữ cảnh giữa các bước.
- **Không phải bộ chứng minh định lý toán học (Formal Theorem Prover)**: Việc trích xuất và xếp hạng bằng chứng vẫn dựa trên lexical/concept ranking và prompt hướng dẫn suy luận. Hệ thống không bảo đảm 100% không bỏ sót nếu người dùng đặt câu hỏi dùng từ ngữ hoàn toàn không trùng khớp với catalog alias.

---

## 2. Ngân sách truy vấn và giới hạn vòng lặp (Bounded Budget)
- **Số lượng requirements tối đa**: Mặc định 3 requirements (`MULTIHOP_MAX_REQUIREMENTS=3`). Các câu hỏi phức hợp chứa 4–5 ý sẽ được cắt gọn về 3 yêu cầu quan trọng nhất.
- **Số vòng mở rộng (Expansion Rounds)**: Tối đa 1 vòng mở rộng (`MULTIHOP_MAX_EXPANSION_ROUNDS=1`) và tối đa 4 lượt search (`MULTIHOP_MAX_SEARCH_CALLS=4`) để bảo đảm độ trễ phản hồi tương tác (interactive SLA < 10 giây). Các bài toán đòi hỏi chuỗi bắc cầu trên 3 bước sẽ trả lời phần có nguồn và ghi nhận phần còn thiếu.
- **Ngân sách context**: Tối đa 20.000 ký tự (`MULTIHOP_CONTEXT_MAX_CHARS=20000`). Khi vượt quá ngân sách, hệ thống ưu tiên giữ trọn vẹn chunk điều kiện và ghi rõ các requirement bị thiếu context trong trace, thay vì cắt cụt đoạn văn.

---

## 3. Phạm vi dữ liệu và pháp lý (Scope & Provenance)
- **Corpus 173 tài liệu Made Tech Handbook (UK)**: Dữ liệu nguồn là sổ tay nhân viên doanh nghiệp tại Anh bằng tiếng Anh. Khi người dùng hỏi về các chế độ đặc thù của Luật Lao động Việt Nam (BHXH, BHYT, trợ cấp thôi việc theo luật VN), hệ thống phát hiện scope mismatch và từ chối suy diễn, yêu cầu người dùng đối chiếu tài liệu nội địa hoặc hỏi HR.
- **Tính độc lập của thẩm quyền phê duyệt**: Việc một người là `Line Manager` phê duyệt thử việc hoặc duyệt nghỉ phép **không** đồng nghĩa người đó có thẩm quyền giải ngân các khoản vay tài chính (như Season Ticket Loan). Hệ thống nghiêm cấm việc suy diễn thẩm quyền chéo khi tài liệu không mô tả.

---

## 4. Kiểm tra trích dẫn và Entailment
- **Kiểm tra tất định (Deterministic checks)**: `answer_issues` rà soát số liệu, đơn vị, tiền tệ và chỉ số trích dẫn `[1]`, `[2]` đối chiếu trực tiếp với registry. Đây là bộ lọc guardrail ngăn ngừa bịa số liệu, không thể thay thế cho đánh giá chuyên gia nhân sự đối với các trường hợp tranh chấp chính sách phức tạp.
