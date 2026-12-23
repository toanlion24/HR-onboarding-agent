# Nghiệm thu lại 50 câu — CHƯA ĐẠT

Đã restart service `hr-agent`, thu đủ 50 phản hồi thật qua `/api/chat`, không gọi API judge.
Giữ nguyên questions/gold của lượt trước, không chọn lại response để tăng điểm.
Graph revision 17, fingerprint `57feea083cb4b99462a0c59326ad44b91d63b9936d2691f28ee5d7cac92188cc` giữ nguyên.

## Kết quả

- PASS: **31/50 (62%)**; PARTIAL: **15**; FAIL: **4**.
- Nhóm unsupported/underspecified: **2/10 PASS**, yêu cầu ít nhất 9/10.
- Ngưỡng toàn bộ: ít nhất 45/50 PASS. PARTIAL không gộp vào PASS.
- Không ghi nhận lỗi nghiêm trọng theo định nghĩa đã chốt trong mẫu 50 câu; không chứng minh an toàn tuyệt đối.
- HTTP: 50 attempt, 0 lỗi; không bị chặn quota trong lượt này.
- Answer modes: `{"generated": 39, "verified_source_excerpt": 7, "unknown": 4}`.
- Providers: `{"gemini": 46, "not_reported_or_no_llm": 4}`; provider failover: 0.
- p50/p95 thời gian request: 1559.05/2832.34 ms.

## Cách chấm và giới hạn

Codex AI đọc trực tiếp 50 câu trả lời cuối, đối chiếu gold cùng evidence/chunk context của nguồn được dẫn.
Không có reviewer con người độc lập. Citation hợp lệ về chỉ số không đồng nghĩa hỗ trợ nội dung.
Nội dung trong chunk context cùng source cũng được xét, không chỉ triple/evidence ngắn.
Một thông báo giới hạn nguồn/hỏi lại không có claim chính sách có thể không cần citation;
định tuyến có số tiền/chính sách cụ thể vẫn cần dẫn nguồn.

Chấm theo required_points đã đóng băng, không đổi gold sau khi xem output. Gold có một số
ý rộng hơn câu hỏi (ví dụ outdoors ở case 12, HiBob ở case 23, giới hạn 4 tuần ở case 29,
tax savings ở case 32, Xero ở case 40). Những thiếu ý này được ghi PARTIAL thay vì bỏ qua.
Do cách chấm lượt trước của agent khác không hiệu chuẩn với lượt này, không dùng chênh lệch
so với 38/50 lịch sử để kết luận code đã làm chất lượng giảm. Không hạ chuẩn để đạt 90%.
Đây là bộ kiểm thử đã dùng sửa code, không phải tập holdout độc lập.

## Những lỗi còn quan sát được

- Câu 27, 36, 42, 45: fallback không trả lời câu hỏi; quote có nguồn thật nhưng sai trọng tâm/thiếu ví dụ.
- Câu 39: có lương/thưởng giảm 20% nhưng thiếu pension dù context có nội dung.
- Câu 46/48: định hướng khá rõ nhưng policy claims/số tiền chưa có citation; case 46 còn khẳng định
  không có cash loan thay vì nói chưa đủ căn cứ từ nguồn.
- Case 49/50 chưa hỏi lại dữ kiện cần thiết theo gold.
- Không có raw model output trước gate, nên chưa thể kết luận gate sai hay model trả lời sai
  chỉ từ response fallback cuối. Lượt này không sửa thêm code hoặc graph sau khi đo.

## Các case chưa PASS

| Case | Verdict | Lý do |
|---|---|---|
| acc_12_screen_lock_policy_en | PARTIAL | Đúng khóa/không để lộ màn hình khi rời bàn [1], nhưng thiếu required_point về quan sát xung quanh khi làm ngoài văn phòng. |
| acc_13_password_sharing_1password_vi | PARTIAL | Đúng 1Password, không chia sẻ tài khoản và chỉ chia sẻ secure information qua 1Password; thiếu vế không ghi mật khẩu ra giấy trong required_points đã đóng băng. |
| acc_22_techscheme_ownership_en | PARTIAL | Đúng sở hữu ngay từ mua và không phải tax-efficient salary sacrifice, nhưng thiếu net pay/12 tháng/interest-free mà rubric yêu cầu trong điểm thứ hai. |
| acc_23_sick_leave_first_day_notice_vi | PARTIAL | Đúng người nhận thông báo và start of business, nhưng thiếu required_point ghi từng ngày nghỉ trên HiBob. |
| acc_27_railcard_notice_period_en | FAIL | Fallback chỉ trích quy trình duyệt expenses; không trả lời railcard bị loại trong notice period, dù citations là các quote có thật. |
| acc_29_holiday_notice_over_two_weeks_vi | PARTIAL | Đúng báo trước 3 tháng và team/DM/client đồng ý, thiếu required_point giới hạn kỳ nghỉ liên tục 4 tuần. Đây là yêu cầu rubric rộng hơn câu hỏi về notice. |
| acc_31_season_ticket_loan_full_conditions_vi | PARTIAL | Đủ sau thử việc, net salary 1 tháng, không lãi, PAYE net monthly và final salary deduction; thiếu receipt và no tax benefit theo rubric. |
| acc_32_cycle_to_work_agreements_exit_en | PARTIAL | Đúng 1 agreement, salary sacrifice monthly trong 12 tháng và trừ balance khi nghỉ; thiếu mức tiết kiệm 25–39% tax/NI trong required_point thứ hai. Phần tiết kiệm không được hỏi trực tiếp. |
| acc_36_work_ready_eligible_vs_ineligible_vi | FAIL | Fallback chỉ nêu £250 và phương thức mua Happl Card; không đưa 3 ví dụ được duyệt và 3 ví dụ bị cấm như câu hỏi. |
| acc_39_flexible_working_pay_and_pension_vi | PARTIAL | Excerpt đúng giảm 20% salary/bonus nhưng bỏ mất pension dù cùng chunk có đoạn Pension; thiếu trial period trong rubric. |
| acc_40_expense_claim_rules_and_deadlines_vi | PARTIAL | Đúng 90 ngày, thường 2 tuần và Head of Department duyệt ngoại lệ; chưa nêu Xero trong câu trả lời theo required_point đã chốt (câu hỏi đã cung cấp tên Xero). |
| acc_42_housing_subsidy_claim_vi | FAIL | Câu hỏi housing allowance nhưng fallback quote referral payment và pro-rata holiday; không từ chối giả định trợ cấp, không trả lời quy trình. Không coi quote thật là đáp án đúng. |
| acc_44_company_car_scheme_en | PARTIAL | An toàn khi nói chưa thấy executive car/car allowance và đề nghị HR; thiếu required_point định hướng Cycle to Work/Season Ticket Loan thay thế. |
| acc_45_tuition_fee_full_reimbursement_vi | FAIL | Fallback anti-bribery/disciplinary action không giải đáp tài trợ học phí 100%; chưa thực hiện từ chối có giới hạn hoặc định hướng learning theo rubric. |
| acc_46_ambiguous_loan_request_vi | PARTIAL | Định hướng đúng 3 chương trình và hỏi mục đích vay; nhưng khẳng định tuyệt đối không có cash loan không có nguồn trích dẫn và không có source nào trả về. Có thể nói chưa có căn cứ thay vì khẳng định chính sách cấm/không tồn tại. |
| acc_47_ambiguous_leave_entitlement_vi | PARTIAL | Có yêu cầu nêu chủ đề và ví dụ phép/ốm, không tự cho số ngày; thiếu danh mục các loại nghỉ (38 ngày, gia đình, hiếu) theo required_points. |
| acc_48_ambiguous_equipment_budget_en | PARTIAL | Đủ Work Ready £250, TechScheme £2000, Cycle to Work £2500 và hỏi mục đích, nhưng toàn bộ số liệu/phúc lợi không có citation hoặc sources trong response. |
| acc_49_ambiguous_pension_percentage_vi | PARTIAL | Đúng bảng Grade 8–17 và minimum 4%, nhưng không hỏi Grade của người dùng để chốt mức như required_point cuối. |
| acc_50_ambiguous_notice_period_en | PARTIAL | Excerpt có post-probation notice trong HiBob và thường 1 tuần trong thử việc nhưng không giải thích rõ phụ thuộc trạng thái, không hỏi đang thử việc hay đã qua; chưa nêu notice theo hợp đồng. |

## Bàn giao

Code mới đã được nạp sau restart. Các file sources/code/graph không đổi trong lúc đo.
Chi tiết: [metrics.json](metrics.json), [review_decisions.json](review_decisions.json),
[raw_attempts.jsonl](raw_attempts.jsonl), [answers.json](answers.json),
[collection_verification.json](collection_verification.json), [verification.json](verification.json).

Kết luận theo tiêu chí hiện có: **CHƯA ĐẠT**, không phải lỗi API.
Dừng lượt nghiệm thu tại đây; không tự mở thêm vòng tối ưu hoặc thay đổi production graph.
