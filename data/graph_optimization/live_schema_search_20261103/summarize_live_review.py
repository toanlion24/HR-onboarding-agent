"""Package Codex's source-based decisions; this is not an automated semantic judge."""
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent
load = lambda name: json.loads((HERE/name).read_text(encoding='utf-8'))
initial = load('answer_review.json')
known = {(r['case_id'], r['bfs_enabled']): r for r in initial['reviews']}
notes = {
    'two_budgets': 'GBP 250 Work Ready and GBP 2500 Cycle to Work are correct; candidate omits mandatory DSE prerequisite while mentioning day-one availability.',
    'loan_exit': 'Outstanding Season Ticket Loan balance deducted from final salary; applies to leaving before repayment completes.',
    'holiday_carry': 'Before fix, citation gate replaced a correct uncertainty response with an irrelevant holiday approval excerpt.',
    'tech_approval': 'Before ranking fix, people-team approval was omitted despite its explicit Fact; candidate fallback also lost the Friday schedule.',
    'rent_unknown': 'Safely reports insufficient evidence; does not invent a rent allowance.',
    'leave_ambiguous': 'Asks leave type before selecting a notice rule; no source/model required.',
    'leave_followup': 'Prior user annual-leave topic is retained; correctly cites 3 months notice for greater than 2 weeks.',
    'parental': '16 weeks maternity full pay, 10 weeks paternity full pay, and 26 weeks worked at childbirth are retained.',
}
raw = {}
for artifact in ('answers/results.json', 'answers_resume/results.json'):
    for row in load(artifact)['calls']:
        if row['status'] == 'ok':
            raw[row['id'], row['bfs_enabled']] = (row, artifact)

before = []
for key, (row, artifact) in raw.items():
    if key in known:
        review = dict(known[key])
    else:
        case, bfs = key
        verdict = ('FAIL' if case == 'holiday_carry' or case == 'tech_approval' and bfs else
                   'PARTIAL' if case == 'tech_approval' or case == 'two_budgets' and bfs else 'PASS')
        review = {'case_id': case, 'bfs_enabled': bfs, 'verdict': verdict, 'rationale': notes[case]}
    review['artifact'] = artifact
    review['answer'] = row['result']['answer']
    before.append(review)
assert len(before) == 30
(HERE/'answer_review_30_before_fixes.json').write_text(json.dumps(before, ensure_ascii=False, indent=2), encoding='utf-8')

latest = { (r['case_id'], r['bfs_enabled']): dict(r) for r in before }
for artifact in ('targeted_after_fixes/results.json', 'tech_rank_verified/results.json'):
    for row in load(artifact)['calls']:
        if row['status'] != 'ok':
            continue
        if row['id'] == 'tech_approval' and artifact != 'tech_rank_verified/results.json':
            continue  # First targeted run still failed; retain its raw artifact.
        latest[row['id'], row['bfs_enabled']] = {
            'case_id': row['id'], 'bfs_enabled': row['bfs_enabled'], 'verdict': 'PASS',
            'rationale': ('Pure uncertainty is preserved without a forced irrelevant quote.' if row['id']=='holiday_carry'
                          else 'Correctly cites a member of the people team as approver and Friday afternoon review schedule.'),
            'artifact': artifact, 'answer': row['result']['answer']}

report = {'reviewer': 'Codex source-based review, not independent HR/legal sign-off',
    'evaluation': '30 initial responses plus targeted retests of changed paths; not a fresh 30-case run on one final version',
    'before_fixes': dict(Counter(r['verdict'] for r in before)),
    'latest_observations': dict(Counter(r['verdict'] for r in latest.values())),
    'baseline_latest': dict(Counter(r['verdict'] for r in latest.values() if not r['bfs_enabled'])),
    'candidate_latest': dict(Counter(r['verdict'] for r in latest.values() if r['bfs_enabled'])),
    'initial_rate_limit_errors': 3, 'cohort_complete_after_resume': True,
    'semantic_verdict_not_derived_from_citation_id_validity': True,
    'reviews': list(latest.values())}
(HERE/'answer_review_30_latest.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps({k:v for k,v in report.items() if k!='reviews'}, indent=2))
