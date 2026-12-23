# Semantic review and local fixes

Automatic prechecks do not establish that an answer addresses the question,
preserves eligibility conditions, or is entailed by its citations. Fallbacks
and keyword/number matches are not awarded semantic passes.

`scripts.expert_judge` and `scripts.judge_answers` now use the same review
protocol. Without explicit decisions every semantic verdict remains pending:

```sh
python -m scripts.expert_judge --output data/graph_optimization/answer_review_report.json
python -m scripts.expert_judge --decisions path/to/answer_decisions.json --output path/to/report.json
```

A decisions file declares its reviewer and per-case verdict/reason, with typed
outcomes for conditions, citation support, critical errors and scope. Unsupported
cases also require an explicit refusal decision. The binding pins raw answers,
fixtures and source file hashes. Changed inputs reject old decisions. Case IDs
must be unique and match the collection. Partial review reports show reviewed
and pending counts; they do not publish system accuracy from a partial sample.

These reports assess stored historical responses. They do not certify a newly
edited or deployed runtime merely because the stored collection used to pass.

## Reviewing graph assertions

```sh
python -m scripts.review_approved_facts --output path/to/queue.json
```

This command is read-only. It exports source context and a pinned hash per fact.
Priority flags are review aids, not verdicts. The old automatic migration entry
points now generate this queue and have no apply option.

Fact `review_status=approved` is a legacy automatic type-check label, not a direct
semantic decision. The local response code treats these triples like
`needs_review`: use verbatim evidence/context rather than trusting the extracted
predicate. `reviewed_source` is reserved for explicitly source-reviewed assertions.
Document approval for retrieval and fact semantic review are separate concepts.

The current draft has not changed production or Neo4j. A later applied migration
must verify its source/fact binding and expected generation, back up the scope,
and preserve evidence/provenance; changing type contracts alone is not approval.
