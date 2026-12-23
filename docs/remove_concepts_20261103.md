# Bỏ CONCEPTS khỏi runtime

Đã xóa từ điển CONCEPTS, concepts(), match_strength và relation_preferences khỏi graph_search.py, thay vì chuyển từ điển sang nơi khác.

Các hàm chuẩn hóa phrase/contains và literal tokens phục vụ diagnostic được tách sang text.py. Không còn token @concept hoặc lookup từ vựng chủ đề trong các hàm này. GraphSearch còn re-export utility để giữ tương thích các caller chuẩn hóa hiện tại.

Fallback trích toàn đoạn nguồn đã được retrieval chấp nhận theo thứ tự retrieval. Không tìm lại theo question keywords, không chấm topic/facet, không cắt condition/exception. Giữ số citation hiện có, loại nguồn trùng theo source/version/text, chặn draft/quarantine và bỏ nguyên đoạn quá budget.

Conversation không còn dùng từ điển chính sách để cho phép resolve hoặc gắn lịch sử. Chỉ gắn user history cho tham chiếu/ngữ pháp tiếp nối; câu nêu chủ đề mới để nguyên cho resolver. Assistant history không được dùng làm nguồn chính sách.

Các test cũ về concept mappings được thay bằng contract không có vocabulary gate và normalization thuần túy. Test fallback từ chối bằng lexical được thay bằng contract chỉ render admitted evidence; việc đánh giá relevance thuộc pipeline retrieval. Test no-context dùng retrieval rỗng và tách resolver khỏi model trả lời chính sách. Không bỏ test số liệu, điều kiện, an toàn hoặc citation.

Regression bổ sung: tests/test_no_concept_fallback.py kiểm tra không có định nghĩa/import/call CONCEPTS trong runtime, câu diễn đạt mới, thứ tự/citation, điều kiện, version/dedup, quarantine, budget và lịch sử user-only.

Kiểm thử: toàn bộ `tests` đạt **262 passed, 50 skipped**, 29 subtests passed trong 138,70 giây; 13 warning có sẵn. Log: data/codex_remove_concepts_tests.log. Sau chỉnh cuối về ID trong trace budget và dọn helper không dùng, chạy lại 16 test fallback/citation liên quan, tất cả PASS.

Không thay graph, corpus, index, .env hoặc restart production trong thay đổi này. Các vấn đề admission/deadline/coordinator khác của đợt review trước không nằm trong bản sửa tập trung này.
