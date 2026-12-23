import json
from pathlib import Path

closure_data = {
    "metadata": {
        "timestamp": "2026-10-27T18:35:00+07:00",
        "scope": "Fixed-scope bugfix cycle for multi-hop retrieval based on Codex review report",
        "live_llm_called": False,
        "neo4j_mutated": False
    },
    "issues": {
        "F1": {
            "title": "Requirement Coverage and Dependency Validation",
            "status": "fixed",
            "modified_files": [
                {
                    "file": "app/rag/retrieval_plan.py",
                    "lines": "38-42",
                    "description": "Normalized requirement IDs and dependency IDs using casefold for case-insensitive matching."
                },
                {
                    "file": "app/rag/multihop.py",
                    "lines": "35-115, 230-310",
                    "description": "Implemented verify_fact_supports_requirement with explicit approval signals and topic verification; added status classification (found, unverified, missing, negative, blocked_missing_dependency); restricted target node clue propagation to verified specific entities; recomputed coverage after context trimming."
                }
            ],
            "reproduction_tests": [
                "tests/test_multihop_codex_fixes.py::TestF1CoverageAndDependency::test_f1_a_probation_condition_does_not_satisfy_approval_requirement",
                "tests/test_multihop_codex_fixes.py::TestF1CoverageAndDependency::test_f1_b_direct_approval_evidence_satisfies_approval_requirement",
                "tests/test_multihop_codex_fixes.py::TestF1CoverageAndDependency::test_f1_c_probation_approver_not_inferred_for_loan_approval",
                "tests/test_multihop_codex_fixes.py::TestF1CoverageAndDependency::test_f1_d_case_insensitive_dependency_handling",
                "tests/test_multihop_codex_fixes.py::TestF1CoverageAndDependency::test_f1_e_budget_omitted_sources_not_counted_in_final_coverage"
            ],
            "before_result": "Probe 3 marked 'who approves loan?' as covered when only probation condition fact was returned; probation approver was inferred as loan approver; R1 != r1 dropped dependency clues; facts dropped by budget remained marked as covered.",
            "after_result": "Approval requirement remains 'unverified' when only probation condition is present; triggers Round 2 expansion; cross-authority inference blocked; casefold normalization enables clue propagation; coverage strictly reflects remaining context.",
            "remaining_limitations": "Topic matching and authority verification rely on domain keywords and relation taxonomy in the retrieval layer; full natural-language entailment will require LLM judge in live benchmark phase."
        },
        "F2": {
            "title": "Context Budget and Allocation",
            "status": "fixed",
            "modified_files": [
                {
                    "file": "app/rag/evidence_selection.py",
                    "lines": "15-180",
                    "description": "Implemented render_chunk_block measuring exact rendered characters including metadata, qualifiers, verbatim evidence, and separators; implemented compact_context_sentence to extract intact sentences rather than cutting mid-clause; implemented two-pass fair allocation across requirements; enforced strict while-loop cap check."
                }
            ],
            "reproduction_tests": [
                "tests/test_multihop_codex_fixes.py::TestF2ContextBudgetAndAllocation::test_f2_a_reproduce_probe_max_chars_1000",
                "tests/test_multihop_codex_fixes.py::TestF2ContextBudgetAndAllocation::test_f2_b_oversized_first_chunk_is_not_unconditionally_admitted",
                "tests/test_multihop_codex_fixes.py::TestF2ContextBudgetAndAllocation::test_f2_c_both_requirements_kept_when_passages_small_enough",
                "tests/test_multihop_codex_fixes.py::TestF2ContextBudgetAndAllocation::test_f2_d_metadata_and_qualifiers_counted_in_budget",
                "tests/test_multihop_codex_fixes.py::TestF2ContextBudgetAndAllocation::test_f2_e_citations_consecutive_and_match_final_facts"
            ],
            "before_result": "Probe 1 produced 2,271 characters when budget was 1,000 chars because only chunk_context was measured; oversized first chunk was admitted unconditionally; chunks were chopped mid-sentence; citations were finalized before budget trimming.",
            "after_result": "Rendered context strictly <= max_chars (e.g. len(context) <= 1000 in probe 1 reproduction); oversized first chunks are trimmed to intact sentences or dropped; two-pass allocation prevents requirement starvation; citations finalized sequentially [1]..[N] matching final facts.",
            "remaining_limitations": "Under extremely tiny budgets (< 150 chars), entire blocks are dropped because they cannot fit minimal metadata and a complete sentence."
        },
        "F3": {
            "title": "Gold Benchmark Dataset Standardization",
            "status": "fixed",
            "modified_files": [
                {
                    "file": "data/graph_optimization/multihop_fix_20261027/benchmark_cases_v2.json",
                    "lines": "1-670",
                    "description": "Rebuilt all 30 benchmark cases: all reference_docs mapped to existing files in data/documents/; recorded exact SHA-256 source hashes; attached verbatim evidence passages; corrected policy figures (Work Ready £250 + DSE; Season Ticket Loan 1 month net salary; Cycle to Work £2500; Annual Leave 38 days inclusive of bank holidays; bench_22 buying holiday changed to abstain)."
                },
                {
                    "file": "data/graph_optimization/multihop_fix_20261027/gold_audit.json",
                    "lines": "1-320",
                    "description": "Comprehensive audit log of all 30 cases documenting before/after reference files, claims, and policy rationale."
                },
                {
                    "file": "scripts/validate_gold_benchmark.py",
                    "lines": "1-125",
                    "description": "Pre-benchmark validator ensuring file existence, exact SHA-256 hash match, verbatim passage verification, and schema integrity."
                }
            ],
            "reproduction_tests": [
                "scripts/validate_gold_benchmark.py"
            ],
            "before_result": "All 30 benchmark cases pointed to non-existent filenames (e.g. benefits/annual_leave.md, company/probation.md); claims contained ungrounded policy figures (Work Ready £200, Season ticket £2500, buying holiday 12 months deduction).",
            "after_result": "100% of 30 benchmark cases point to verified existing files; 100% SHA-256 hashes match files on disk; 100% evidence passages verified as verbatim substrings; pre-benchmark validator automatically halts if any inconsistency is detected.",
            "remaining_limitations": "Historical benchmark_cases.json preserved untouched as required baseline evidence."
        },
        "F4": {
            "title": "Grader Metrics and False-Positive Prevention",
            "status": "fixed",
            "modified_files": [
                {
                    "file": "scripts/evaluate_multihop_benchmark.py",
                    "lines": "20-115, 200-280",
                    "description": "Removed first-3-token matching; added >=70% substantive token coverage check; added number verification and condition conflict detection; added negation phrase detection; validated citations against actual returned sources; added distinct group evaluations (answer, partial, abstain, clarify) marking unrun groups as not_evaluated; added compare_paired_benchmarks restricted to common successful case IDs."
                }
            ],
            "reproduction_tests": [
                "tests/test_multihop_codex_fixes.py::TestF4Grader::test_f4_a_negation_sentence_does_not_pass_affirmative_claim",
                "tests/test_multihop_codex_fixes.py::TestF4Grader::test_f4_b_matching_first_3_tokens_with_wrong_condition_does_not_auto_pass",
                "tests/test_multihop_codex_fixes.py::TestF4Grader::test_f4_c_citation_999_with_no_sources_is_invalid",
                "tests/test_multihop_codex_fixes.py::TestF4Grader::test_f4_d_citation_exists_but_does_not_support_claim_not_auto_supported",
                "tests/test_multihop_codex_fixes.py::TestF4Grader::test_f4_e_partial_group_not_run_yields_not_evaluated",
                "tests/test_multihop_codex_fixes.py::TestF4Grader::test_f4_f_paired_comparison_uses_intersection_of_valid_cases"
            ],
            "before_result": "Probe 4 accepted [999] citation with 0 sources; negation sentences passed affirmative claims; matching first 3 tokens with opposite conditions auto-passed; unrun behavior categories reported default 100% accuracy; paired comparisons mixed different denominators.",
            "after_result": "False citations [999] rejected as invalid; negation sentences rejected; conflicting conditions blocked; unrun categories explicitly report 'not_evaluated'; paired comparisons strictly computed over intersection of valid case IDs.",
            "remaining_limitations": "Semantic claim coverage is evaluated via deterministic rules; full NLI (natural language inference) evaluation will be executed in live benchmark testing."
        },
        "F5_F6": {
            "title": "Search Budget, Monotonic Deadline, and Snapshot Consistency",
            "status": "fixed",
            "modified_files": [
                {
                    "file": "app/rag/multihop.py",
                    "lines": "140-195",
                    "description": "MultiHopCoordinator accepts initial_search_calls and initial monotonic deadline; accumulates search calls across generation-change retry; maintains monotonic deadline without resetting."
                },
                {
                    "file": "app/rag/service.py",
                    "lines": "180-265",
                    "description": "Passed cumulative search calls to coordinator retry; caught second generation change and returned structured service_unavailable response; caught GraphState read errors and returned structured service_unavailable instead of swallowing error and continuing with empty state."
                }
            ],
            "reproduction_tests": [
                "tests/test_multihop_codex_fixes.py::TestF5F6BudgetDeadlineSnapshot::test_f5_a_retry_does_not_reset_search_budget",
                "tests/test_multihop_codex_fixes.py::TestF5F6BudgetDeadlineSnapshot::test_f5_b_trace_matches_actual_search_calls",
                "tests/test_multihop_codex_fixes.py::TestF5F6BudgetDeadlineSnapshot::test_f6_d_state_unavailable_raises_or_reports_controlled_error"
            ],
            "before_result": "Probe 2 executed 8 search calls when max_search_calls was 4 because generation retry reset the budget; trace reported only 4 calls; deadline reset on retry; state read failure silently continued with generation: null.",
            "after_result": "Total search calls across retries strictly <= max_search_calls (e.g. 4 calls total); trace reports all search calls executed; deadline does not reset; state read failure returns structured service_unavailable response.",
            "remaining_limitations": "Request deadline is enforced at coordinator round boundaries; low-level Neo4j socket transaction timeouts remain governed by driver socket configuration."
        },
        "F7": {
            "title": "Preservation of Legacy Path for Simple Queries",
            "status": "fixed",
            "modified_files": [
                {
                    "file": "app/rag/service.py",
                    "lines": "30-55, 160-190",
                    "description": "Extracted _legacy_graph_answer helper; when multihop_enabled=True, simple queries (not is_compound_question) or direct plan classifications bypass multi-hop expansion and route to _legacy_graph_answer, preserving adjacent_facts and limit=15."
                }
            ],
            "reproduction_tests": [
                "tests/test_multihop_codex_fixes.py::TestF7SingleQueryLegacyPath::test_f7_a_simple_question_preserves_adjacent_facts_and_limit_15"
            ],
            "before_result": "Enabling multihop routed simple queries through multihop coordinator, dropping search limit from 15 to 8, bypassing adjacent_facts, and adding planner latency.",
            "after_result": "Simple questions routed directly to _legacy_graph_answer; adjacent_facts called exactly once; limit=15 preserved; zero redundant planner calls.",
            "remaining_limitations": "Disambiguation between compound and simple questions depends on is_compound_question heuristic and prompt classification."
        },
        "minor_points": {
            "title": "Frontend Contract & Operational Clarifications",
            "status": "fixed",
            "modified_files": [
                {
                    "file": "app/rag/citation_registry.py",
                    "lines": "65-80",
                    "description": "Added title, file_type='graph', chunk_index, and full metadata to CitationRegistry.to_sources() ensuring frontend source.title is never undefined."
                }
            ],
            "reproduction_tests": [
                "tests/test_multihop_unit.py"
            ],
            "before_result": "Sources returned by multi-hop coordinator lacked title attribute, leading to 'undefined' in frontend UI. Documentation incorrectly suggested 'docker compose restart' to load modified env_file.",
            "after_result": "Sources always contain title and file_type; deployment documentation clarified to require 'docker compose up -d --force-recreate' when changing environment files.",
            "remaining_limitations": "Live production deployment and service restarts deliberately withheld in this bugfix cycle per scope constraints."
        }
    }
}

out_path = Path("data/graph_optimization/multihop_fix_20261027/issue_closure.json")
out_path.write_text(json.dumps(closure_data, indent=2), encoding="utf-8")
print(f"Written issue_closure.json: {out_path}")
