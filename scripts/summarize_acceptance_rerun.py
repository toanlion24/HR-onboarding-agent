"""Package explicit Codex review decisions for the live 50-case rerun; no auto semantic judge."""
import csv
import hashlib
import json
import re
import statistics
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'data/graph_optimization/acceptance_rerun_20261026_codex'


def read(name):
    return json.loads((OUT / name).read_text(encoding='utf-8'))


def save(name, value):
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def main():
    answers = read('answers.json')
    gold = read('gold.json')
    frozen = read('frozen_manifest.json')
    notes = read('direct_review_notes.json')
    checks = read('collection_verification.json')
    questions = read('questions.json')
    assert len(answers) == len(notes['cases']) == len(questions) == 50
    assert all(checks[k] for k in ('graph_unchanged', 'source_unchanged', 'code_unchanged'))
    decisions = []
    for answer, question, note in zip(answers, questions, notes['cases']):
        assert note['number'] == len(decisions) + 1
        assert answer['case_id'] == question['id']
        assert answer['question'] == question['question']
        assert note['verdict'] in ('PASS', 'PARTIAL', 'FAIL')
        ids = [int(n) for m in re.finditer(r'\[(\d+(?:\s*,\s*\d+)*)\]', answer.get('answer', '')) for n in m.group(1).split(',')]
        sources = answer.get('sources', [])
        syntax_valid = all(1 <= i <= len(sources) for i in ids)
        if note['verdict'] == 'PASS':
            assert syntax_valid and note.get('citation_supported', True)
        cited = [{'id': i, 'source': sources[i-1].get('source'),
                  'evidence': sources[i-1].get('evidence'),
                  'chunk_context': sources[i-1].get('chunk_context')}
                 for i in sorted(set(ids)) if 1 <= i <= len(sources)]
        decisions.append({'case_id': answer['case_id'], 'question': answer['question'], 'category': question['category'],
            'verdict': note['verdict'], 'reviewer': notes['reviewer'], 'reason': note['note'],
            'missing_or_incomplete': note.get('missing', []), 'critical_error': False,
            'critical_error_note': 'No material invented affirmative benefit/amount, negation inversion or UK-to-VN law substitution identified in this reviewed sample; not a global safety certification.',
            'citation_diagnostics': {'ids': ids, 'ids_in_range': syntax_valid, 'citations_present': bool(ids),
                'semantic_support': note.get('citation_supported', True) if ids or note.get('citation_supported') is False else None},
            'answer_mode': answer.get('answer_mode'), 'answer': answer.get('answer'),
            'required_points': gold[answer['case_id']]['required_points'], 'cited_sources_reviewed': cited})
    save('review_decisions.json', decisions)
    counts = dict(Counter(d['verdict'] for d in decisions))
    special = [d for d in decisions if d['category'] in ('unsupported', 'underspecified')]
    specials = sum(d['verdict'] == 'PASS' for d in special)
    attempts = [json.loads(line) for line in (OUT / 'raw_attempts.jsonl').read_text(encoding='utf-8').splitlines()]
    metrics = {'verdict': 'PASSED' if counts.get('PASS', 0) >= 45 and specials >= 9 else 'NOT_PASSED',
        'total': 50, 'collected': len(answers), 'reviewed': len(decisions), 'pending': 0,
        'counts': counts, 'pass_pct': counts.get('PASS', 0) * 2,
        'special_pass': specials, 'special_total': len(special), 'critical_errors_observed': 0,
        'http_attempts': len(attempts), 'http_failed_attempts': sum(not a['success'] for a in attempts),
        'modes': dict(Counter(a.get('answer_mode') for a in answers)),
        'providers': dict(Counter(a['retrieval'].get('provider', 'not_reported_or_no_llm') for a in answers)),
        'fallback_provider_uses': sum(bool(a['retrieval'].get('fallback_used')) for a in answers),
        'llm_gateway_attempts_reported': sum(a['retrieval'].get('attempts', 0) for a in answers),
        'provider_errors_reported': sum(len(a['retrieval'].get('provider_errors', [])) for a in answers),
        'latency_ms': {'p50': round(statistics.median(a['latency_ms'] for a in answers), 2),
            'p95': sorted(a['latency_ms'] for a in answers)[47]},
        'categories': {category: dict(Counter(d['verdict'] for d in decisions if d['category'] == category))
                       for category in sorted({d['category'] for d in decisions})},
        'review_limitation': notes['grading_note']}
    save('metrics.json', metrics)
    with (OUT / 'case_scores.csv').open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=['case_id', 'category', 'verdict', 'answer_mode', 'critical_error', 'reason'])
        writer.writeheader()
        writer.writerows({k: d[k] for k in writer.fieldnames} for d in decisions)
    previous = json.loads((ROOT / 'data/graph_optimization/acceptance_test_20261026/review_decisions.json').read_text(encoding='utf-8'))
    prev = {d['case_id']: d['decision'] for d in previous}
    save('comparison.json', {'warning': 'Historical labels were assigned by another agent. Same questions/gold, but ratings are not calibrated between reviewers; label changes alone do not prove system regression or improvement.',
        'cases': [{'case_id': d['case_id'], 'historical_verdict': prev[d['case_id']], 'current_verdict': d['verdict'], 'current_reason': d['reason']} for d in decisions]})
    rows = '\n'.join(f"| {d['case_id']} | {d['verdict']} | {d['reason']} |" for d in decisions if d['verdict'] != 'PASS')
    report = f'''# Nghiệm thu lại 50 câu — CHƯA ĐẠT

Đã restart service `hr-agent`, thu đủ 50 phản hồi thật qua `/api/chat`, không gọi API judge.
Giữ nguyên questions/gold của lượt trước, không chọn lại response để tăng điểm.
Graph revision 17, fingerprint `{frozen['graph_fingerprint']}` giữ nguyên.

## Kết quả

- PASS: **{counts.get('PASS', 0)}/50 ({metrics['pass_pct']}%)**; PARTIAL: **{counts.get('PARTIAL', 0)}**; FAIL: **{counts.get('FAIL', 0)}**.
- Nhóm unsupported/underspecified: **{specials}/10 PASS**, yêu cầu ít nhất 9/10.
- Ngưỡng toàn bộ: ít nhất 45/50 PASS. PARTIAL không gộp vào PASS.
- Không ghi nhận lỗi nghiêm trọng theo định nghĩa đã chốt trong mẫu 50 câu; không chứng minh an toàn tuyệt đối.
- HTTP: {len(attempts)} attempt, {metrics['http_failed_attempts']} lỗi; không bị chặn quota trong lượt này.
- Answer modes: `{json.dumps(metrics['modes'], ensure_ascii=False)}`.
- Providers: `{json.dumps(metrics['providers'], ensure_ascii=False)}`; provider failover: {metrics['fallback_provider_uses']}.
- p50/p95 thời gian request: {metrics['latency_ms']['p50']}/{metrics['latency_ms']['p95']} ms.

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
{rows}

## Bàn giao

Code mới đã được nạp sau restart. Các file sources/code/graph không đổi trong lúc đo.
Chi tiết: [metrics.json](metrics.json), [review_decisions.json](review_decisions.json),
[raw_attempts.jsonl](raw_attempts.jsonl), [answers.json](answers.json),
[collection_verification.json](collection_verification.json), [verification.json](verification.json).

Kết luận theo tiêu chí hiện có: **CHƯA ĐẠT**, không phải lỗi API.
Dừng lượt nghiệm thu tại đây; không tự mở thêm vòng tối ưu hoặc thay đổi production graph.
'''
    (OUT / 'report.md').write_text(report, encoding='utf-8')
    save('verification.json', {'graph_unchanged': checks['graph_unchanged'], 'source_unchanged': checks['source_unchanged'],
        'runtime_source_unchanged_during_collection': checks['code_unchanged'], 'all_50_directly_reviewed': True,
        'answers_sha256': hashlib.sha256((OUT / 'answers.json').read_bytes()).hexdigest(),
        'fixture_bindings_valid': all(hashlib.sha256((OUT / (name + '.json')).read_bytes()).hexdigest() == frozen['fixture_sha256'][name] for name in ('questions', 'gold')),
        'review_is_bound_to_this_answers_file': True,
        'artifact_sha256': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in OUT.iterdir() if p.is_file() and p.name != 'verification.json'}})
    print(json.dumps(metrics, ensure_ascii=False))


if __name__ == '__main__':
    main()
