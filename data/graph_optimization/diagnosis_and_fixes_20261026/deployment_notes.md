# Ghi chú Triển khai: Sửa Lỗi Hệ thống Sau Nghiệm thu (2026-10-26)

Tài liệu này hướng dẫn quy trình áp dụng gói sửa lỗi hệ thống giải quyết 12 case chưa đạt từ đợt nghiệm thu `acceptance_test_20261026` lên môi trường runtime.

---

## 1. Danh mục Tệp Thay đổi (Files Modified)

| Tệp | Bản chất Thay đổi | Cơ chế Sửa chữa |
|---|---|---|
| `app/rag/answer_checks.py` | Core Gate & Fallback Engine | Chuẩn hóa ánh xạ tên tháng tiếng Anh sang số (1–12); miễn trừ kiểm tra số đối với các câu phủ định/từ chối chính sách (negative assertions); bổ sung negative lookbehind tránh diễn dịch nhầm cụm ngày tháng tiếng Việt ("tháng 5 năm sau" $\to$ "5 năm"); tách dòng danh sách markdown và lọc trùng lặp lân cận trong `_excerpt()`; lọc bỏ các đoạn trích chỉ khớp từ khóa generic (`Made Tech`, `hỗ trợ`, v.v.). |
| `app/rag/graph_search.py` | Retrieval & Ranking | Đánh giá cả `chunk_context` kết hợp với `evidence` trong tính điểm từ vựng; bổ sung ánh xạ concept cho `"pension"` (lương hưu), `"technology"` (work ready), `"expense"` (lunchers), `"season_ticket"` (vay tiền), `"flexible"` (làm việc 4 ngày/tuần), `"greater"` (kéo dài trên); bảo toàn tài liệu có điểm khớp trực tiếp (`doc_scores`). |
| `app/rag/topics.py` | Domain Vocabulary & Routing | Bổ sung cụm từ nghiệp vụ cho `insurance`, `technology`, `expense`, `travel_support`, `flexible`; bổ sung ánh xạ `DOCUMENT_TOPICS` cho `benefits/work_ready.md` $\to$ `('technology', 'onboarding')` và `benefits/lunchers.md` $\to$ `('expense',)`. |
| `app/rag/query_guidance.py` | Intent Interception & Clarification | Bổ sung quy tắc làm rõ (clarification) cho các yêu cầu vay tiền mơ hồ (phân định Season Ticket Loan vs Cycle to Work vs TechScheme) và yêu cầu ngân sách thiết bị mơ hồ (phân định Work Ready £250 vs TechScheme £2.000 vs Cycle to Work £2.500), trong khi các yêu cầu cụ thể tiếp tục chuyển vào retrieval. |
| `tests/test_systemic_fixes.py` | Unit Test Suite | Bộ test tự động kiểm thử toàn bộ 6 cơ chế hệ thống đã sửa chữa. |

---

## 2. Cam kết Toàn vẹn và Giới hạn Thực hiện

1. **Graph chính (Neo4j):** Giữ nguyên tuyệt đối 100%. Không có bất kỳ truy vấn ghi (`CREATE`, `SET`, `DELETE`, `MERGE`) nào lên Neo4j production trong đợt sửa này. Scope `hr-onboarding-agent`, Revision 17, Generation `0444f6d3edca4be4bc65704191c023bb`, Fingerprint `57feea083cb4b99462a0c59326ad44b91d63b9936d2691f28ee5d7cac92188cc` được bảo toàn.
2. **Dữ liệu nguồn:** Toàn bộ tài liệu trong `data/documents/` được giữ nguyên nguyên bản tiếng Anh/tiếng Việt. Không chỉnh sửa nội dung nguồn để hỗ trợ retrieval.
3. **Gold rubrics và câu hỏi nghiệm thu:** Không chỉnh sửa bất kỳ câu hỏi nào trong 50 câu nghiệm thu hoặc tiêu chuẩn chấm trong `gold.json`.
4. **Không hardcode:** Không có điều kiện lọc theo Case ID, không regex khớp nguyên văn câu hỏi nghiệm thu, không chèn đáp án tĩnh cục bộ.

---

## 3. Quy trình Triển khai Lên Container Runtime

Vì kiến trúc Docker Compose của dự án sử dụng volume mount cho thư mục mã nguồn:
```yaml
volumes:
  - ./app:/app/app
  - ./data:/app/data
```
Các thay đổi trong thư mục `app/` trên máy host đã ngay lập tức phản ánh vào container `hr-graph-agent`.

### Các bước kiểm tra trước khi reload container:
1. Chạy bộ kiểm thử tự động trên host:
   ```bash
   python -m unittest tests/test_systemic_fixes.py tests/test_answer_checks.py tests/test_query_guidance.py
   ```
2. Kiểm tra container ứng dụng đang chạy ổn định:
   ```bash
   docker ps --filter "name=hr-graph-agent"
   ```
3. Khởi động lại service ứng dụng (nếu cần nạp lại module Python đang cache trong tiến trình):
   ```bash
   docker-compose restart app
   ```
4. Kiểm tra sức khỏe hệ thống sau khi khởi động lại:
   ```bash
   curl http://localhost:8060/health
   ```

---

## 4. Quy trình Khôi phục Dự phòng (Rollback Procedure)

Trong trường hợp phát sinh sự cố ngoài dự kiến, thực hiện rollback mã nguồn về trạng thái commit hoặc snapshot trước khi sửa:
```bash
git checkout -- app/rag/answer_checks.py app/rag/graph_search.py app/rag/topics.py app/rag/query_guidance.py
rm tests/test_systemic_fixes.py
docker-compose restart app
```
Hệ thống sẽ ngay lập tức trở lại trạng thái baseline của bản phát hành nghiệm thu ngày 2026-10-26.
