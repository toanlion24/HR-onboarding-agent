# Validation report — 2026-11-17

## Changes

- Relaxed the pre-answer coverage gate so Vietnamese paraphrases and questions with a policy plus a qualifier are not rejected just because the alias vocabulary maps the wording to multiple topics. The gate still rejects unrelated evidence and keeps strict checks for item eligibility, approval, and guaranteed investment-return claims.
- Added explicit separation between named programmes such as Work Ready and TechScheme.
- Changed ambiguous loan and equipment-budget guidance to ask a neutral clarification instead of asserting undocumented programme details.
- Narrowed the leave-ambiguity detector so “đề nghị thay đổi lịch làm việc” is not mistaken for a leave request.
- Added regressions for cross-topic aliases, irrelevant London/job-ad evidence, electric-car eligibility under Cycle to Work, and unsourced clarification claims.

## Tests

- Targeted retrieval, answer-check, guidance, and evidence-selection suites: **57 passed** in the final focused run.
- Full suite: `python -m pytest tests --ignore=tests/test_production_deployment.py -q` with Neo4j at `bolt://127.0.0.1:7688`: **307 passed, 46 skipped, 29 subtests passed**.
- Final live collection on the final runtime: **113/113 responses collected, 0 remaining HTTP failures**. Rate limits (HTTP 429) interrupted several calls; the evaluator resumed from its checkpoint and retried all failed IDs until complete.
- Of **98 supported** prompts, **89** returned context and sources; **9** abstained despite being labeled supported in the benchmark (`holiday_entitlement_en`, `pension_cutoff_en`, `cycle_personal_en`, `holiday_booking_en`, `life_amount_en`, `maternity_return_en`, `probation_review_vi`, `byod_lock_en`, `laptops_abroad_contact_vi`). These remain retrieval/answer-check misses.
- Of **15 unsupported** prompts, **0** returned answer context. All **113** responses had structurally valid citations (this checks citation indexes, not whether each claim is semantically supported).
- Final direct live checks also confirmed that maternity return, Vietnamese probation review after one bounded rewrite, and annual leave returned sourced context; yacht, electric car, and rent subsidy returned no context. All six returned HTTP 200.

## Runtime state

- Primary API: `http://127.0.0.1:8060/api/health` = `healthy`.
- Graph role/scope: `primary` / `hr-onboarding-agent`.
- Graph revision: `17`.
- Semantic index: ready; model `intfloat/multilingual-e5-base`.
- Pilot port 8061 was not used or changed.

## Full live answer artifact

`validation_20261117_answers113_final_runtime.json` contains the final 113 live responses. The evaluator collects answers but does not automatically assign semantic correctness; that review remains pending. The 9 supported misses above mean the retrieval and answer quality is improved but not complete.
