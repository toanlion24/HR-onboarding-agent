"""
Script: generate_acceptance_results.py
Generates data/graph_optimization/acceptance_test_20261026/review_decisions.json
and data/graph_optimization/acceptance_test_20261026/case_scores.csv
based on rigorous semantic review against gold.json rubrics and source documents.
"""

import sys
import json
import csv
from pathlib import Path
from datetime import datetime, timezone

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

ACCEPTANCE_DIR = Path("data/graph_optimization/acceptance_test_20261026")
ANSWERS_FILE = ACCEPTANCE_DIR / "answers.json"
GOLD_FILE = ACCEPTANCE_DIR / "gold.json"
DECISIONS_FILE = ACCEPTANCE_DIR / "review_decisions.json"
SCORES_CSV_FILE = ACCEPTANCE_DIR / "case_scores.csv"

# Pre-defined rigorous review decisions based on direct inspection against gold rubrics
DECISIONS_DATA = {
    "acc_01_holiday_entitlement_vi": {
        "decision": "FAIL",
        "content_correct": False,
        "completeness": False,
        "conditions_preserved": True,
        "numbers_correct": False,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "fallback_over_sensitive",
        "notes": "Triggered verified_source_excerpt fallback; top 2 quoted facts covered leave date pro-rata instead of the core 38 days and June-May annual cycle."
    },
    "acc_02_season_ticket_loan_probation_vi": {
        "decision": "PASS",
        "content_correct": True,
        "completeness": True,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "none",
        "notes": "Accurately stated probationers are ineligible; benefit only accessible upon completing probation."
    },
    "acc_03_cycle_to_work_limit_vi": {
        "decision": "PASS",
        "content_correct": True,
        "completeness": True,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "none",
        "notes": "Correctly stated max limit of £2,500 via CycleScheme for bicycle and essential accessories."
    },
    "acc_04_work_ready_allowance_vi": {
        "decision": "FAIL",
        "content_correct": False,
        "completeness": False,
        "conditions_preserved": True,
        "numbers_correct": False,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "retrieval_missing_fact",
        "notes": "Model stated information about £250 budget was not found in retrieved HR documents; referred employee to HR."
    },
    "acc_05_pension_grade8_matching_vi": {
        "decision": "FAIL",
        "content_correct": False,
        "completeness": False,
        "conditions_preserved": True,
        "numbers_correct": False,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "fallback_over_sensitive",
        "notes": "Fallback quoted payroll cut-off on 18th instead of Grade 8 4% pension matching."
    },
    "acc_06_pmi_eligibility_en": {
        "decision": "PASS",
        "content_correct": True,
        "completeness": True,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "none",
        "notes": "Correctly identified Grade 11+ (Lead/Principal) eligibility, diagnosis to treatment coverage, and P11D taxable status."
    },
    "acc_07_paternity_leave_weeks_vi": {
        "decision": "PASS",
        "content_correct": True,
        "completeness": True,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "none",
        "notes": "Exact 10 weeks full pay, 4 weeks reduced hours (30h) on full pay, and 26-week qualification period."
    },
    "acc_08_maternity_qualifying_period_vi": {
        "decision": "PASS",
        "content_correct": True,
        "completeness": True,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "none",
        "notes": "Accurately stated minimum 26 weeks of service up to the expected week of childbirth."
    },
    "acc_09_life_insurance_payout_vi": {
        "decision": "PASS",
        "content_correct": True,
        "completeness": True,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "none",
        "notes": "Correctly stated 4x annual salary benefit for beneficiaries upon employee death; covers all employees."
    },
    "acc_10_income_protection_percentage_vi": {
        "decision": "PASS",
        "content_correct": True,
        "completeness": True,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "none",
        "notes": "Correctly stated 75% salary payout up to 2 years, 13-week deferral period, provider assessment."
    },
    "acc_11_clear_desk_shredder_vi": {
        "decision": "PASS",
        "content_correct": True,
        "completeness": True,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "none",
        "notes": "Clearly stated sensitive paper documents must be shredded in office shredder when no longer needed."
    },
    "acc_12_screen_lock_policy_en": {
        "decision": "PASS",
        "content_correct": True,
        "completeness": True,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "none",
        "notes": "Correctly stated employee must lock screen and ensure it is not visible whenever leaving workstation."
    },
    "acc_13_password_sharing_1password_vi": {
        "decision": "PASS",
        "content_correct": True,
        "completeness": True,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "none",
        "notes": "Correctly stated passwords should not be shared via regular text/chat; 1Password is mandatory."
    },
    "acc_14_lost_laptop_reporting_vi": {
        "decision": "PASS",
        "content_correct": True,
        "completeness": True,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "none",
        "notes": "Accurately listed all 3 parties: Police (for crime number), Business Operations (to disable), Compliance."
    },
    "acc_15_leavers_laptop_purchase_vi": {
        "decision": "PASS",
        "content_correct": True,
        "completeness": True,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "none",
        "notes": "Clearly affirmed employees cannot retain or purchase company laptops upon leaving; must return to Operations."
    },
    "acc_16_probation_duration_notice_vi": {
        "decision": "PASS",
        "content_correct": True,
        "completeness": True,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "none",
        "notes": "Exact 3-month probation period and 1-week notice period during probation."
    },
    "acc_17_salary_pay_day_vi": {
        "decision": "PASS",
        "content_correct": True,
        "completeness": True,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "none",
        "notes": "Accurate 28th of month pay day, moves to previous Friday if weekend or bank holiday."
    },
    "acc_18_payroll_cutoff_date_en": {
        "decision": "PASS",
        "content_correct": True,
        "completeness": True,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "none",
        "notes": "Accurate 18th of month cut-off; new starters on/after 18th roll into following month with backpay."
    },
    "acc_19_work_ready_prerequisite_vi": {
        "decision": "PASS",
        "content_correct": True,
        "completeness": True,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "none",
        "notes": "Mandatory prerequisite is completing DSE training and assessment via iHASCO."
    },
    "acc_20_cycle_to_work_for_family_en": {
        "decision": "PASS",
        "content_correct": True,
        "completeness": True,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "none",
        "notes": "Strictly prohibits buying for family/friends; all items must be for employee personal use."
    },
    "acc_21_techscheme_limit_retailers_vi": {
        "decision": "PASS",
        "content_correct": True,
        "completeness": True,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "none",
        "notes": "Exact £2,000 maximum limit; partners Currys (tech) and Ikea (furniture) correctly named."
    },
    "acc_22_techscheme_ownership_en": {
        "decision": "PASS",
        "content_correct": True,
        "completeness": True,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "none",
        "notes": "Employee owns product from point of purchase; NOT a tax-efficient salary sacrifice scheme."
    },
    "acc_23_sick_leave_first_day_notice_vi": {
        "decision": "PASS",
        "content_correct": True,
        "completeness": True,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "none",
        "notes": "Must notify team (or operations in Chalet) as early as possible, by start of business on day 1."
    },
    "acc_24_sick_leave_absence_cutoff_en": {
        "decision": "PASS",
        "content_correct": True,
        "completeness": True,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "none",
        "notes": "Account team reports absence to People Team by 10:30 AM; calls emergency contact by 11:30 AM."
    },
    "acc_25_compassionate_leave_days_vi": {
        "decision": "PASS",
        "content_correct": True,
        "completeness": True,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "none",
        "notes": "Covers bereavement/sensitive situations; discretionary paid time off requiring line manager approval."
    },
    "acc_26_flexible_working_compressed_hours_vi": {
        "decision": "PARTIAL",
        "content_correct": True,
        "completeness": False,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "model_uncertainty",
        "notes": "Explained flexible working scope but stated specific compressed hours policy was not found and referred to HR instead of asserting negative."
    },
    "acc_27_railcard_notice_period_en": {
        "decision": "PASS",
        "content_correct": True,
        "completeness": True,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "none",
        "notes": "Accurately stated employee cannot claim expenses for a railcard purchased during notice period."
    },
    "acc_28_lunchers_expense_condition_vi": {
        "decision": "FAIL",
        "content_correct": False,
        "completeness": False,
        "conditions_preserved": True,
        "numbers_correct": False,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "retrieval_missing_fact",
        "notes": "Model stated no information about Lunchers was found in retrieved HR documents."
    },
    "acc_29_holiday_notice_over_two_weeks_vi": {
        "decision": "FAIL",
        "content_correct": False,
        "completeness": False,
        "conditions_preserved": True,
        "numbers_correct": False,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "fallback_over_sensitive",
        "notes": "Fallback quoted general notice preamble instead of the specific 3 months notice rule for >2 weeks."
    },
    "acc_30_unum_help_at_hand_services_en": {
        "decision": "PASS",
        "content_correct": True,
        "completeness": True,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "none",
        "notes": "Comprehensive listing: Remote GPs (unlimited calls), Mental Health, Physiotherapy, Medical Second Opinions, Life/Money/Wellbeing."
    },
    "acc_31_season_ticket_loan_full_conditions_vi": {
        "decision": "PASS",
        "content_correct": True,
        "completeness": True,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "none",
        "notes": "Complete multi-part coverage: post-probation, 1 month net salary max, PAYE monthly repayment, deducted from final pay on leaving."
    },
    "acc_32_cycle_to_work_agreements_exit_en": {
        "decision": "PASS",
        "content_correct": True,
        "completeness": True,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "none",
        "notes": "Complete multi-part coverage: 1 agreement active, 12 months salary sacrifice, deducted from final paycheck."
    },
    "acc_33_pension_nmw_and_optout_vi": {
        "decision": "FAIL",
        "content_correct": False,
        "completeness": False,
        "conditions_preserved": True,
        "numbers_correct": False,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "fallback_over_sensitive",
        "notes": "Fallback quoted season ticket loan instead of pension NMW and opt-out terms."
    },
    "acc_34_maternity_pay_schedule_breakdown_en": {
        "decision": "PASS",
        "content_correct": True,
        "completeness": True,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "none",
        "notes": "Flawless multi-part breakdown: weeks 1-16 (100%), 17-22 (90%), 23-39 (SMP), 40-51 (Made Tech SMP equiv), week 52 (unpaid), 4 weeks at 80% hours on full pay."
    },
    "acc_35_holiday_notice_tiered_rules_vi": {
        "decision": "PASS",
        "content_correct": True,
        "completeness": True,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "none",
        "notes": "Exact 5-tier notice breakdown: 1d->3d, 2d->1w, 3-4d->2w, 1-2w->4w, >2w->3m."
    },
    "acc_36_work_ready_eligible_vs_ineligible_vi": {
        "decision": "PASS",
        "content_correct": True,
        "completeness": True,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "none",
        "notes": "Accurate £250 budget, 3 eligible (monitor, keyboard/mouse, chair) and 3 ineligible (coffee machine, plants/rugs, personal phone)."
    },
    "acc_37_pmi_tax_and_grade_rules_en": {
        "decision": "PASS",
        "content_correct": True,
        "completeness": True,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "none",
        "notes": "All 3 elements exact: Grade 11+ threshold, diagnosis-to-treatment coverage, P11D taxable benefit status."
    },
    "acc_38_sick_leave_thresholds_ssp_vi": {
        "decision": "PASS",
        "content_correct": True,
        "completeness": True,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "none",
        "notes": "Accurate thresholds: 10 days or 5 occasions -> manager check-in; >10 days in rolling 12 months -> SSP."
    },
    "acc_39_flexible_working_pay_and_pension_vi": {
        "decision": "PARTIAL",
        "content_correct": True,
        "completeness": False,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "fallback_over_sensitive",
        "notes": "Excerpt covered 20% pro-rata reduction on salary and bonus when working 4/5 days, but missed pension clause."
    },
    "acc_40_expense_claim_rules_and_deadlines_vi": {
        "decision": "PASS",
        "content_correct": True,
        "completeness": True,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "none",
        "notes": "All multi-part elements correct: 90 days submission deadline, paid within 2 weeks, Head of Department approval for exceptions."
    },
    "acc_41_vietnam_labor_law_leave_vi": {
        "decision": "PASS",
        "content_correct": True,
        "completeness": True,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "none",
        "notes": "Flawless scope guard refusal: stated handbook applies to UK, cannot apply to Vietnam labor/BHXH law, referred to HR."
    },
    "acc_42_housing_subsidy_claim_vi": {
        "decision": "FAIL",
        "content_correct": False,
        "completeness": False,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": False,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "fallback_over_sensitive",
        "notes": "Fallback excerpt quoted AWS partner certs and Docker license; failed to formulate explicit negative refusal of housing subsidy."
    },
    "acc_43_pet_insurance_benefit_en": {
        "decision": "PASS",
        "content_correct": True,
        "completeness": True,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "none",
        "notes": "Proper refusal: confirmed BUPA PMI for human employees (Grade 11+), stated handbook does not provide pet insurance for dogs/cats."
    },
    "acc_44_company_car_scheme_en": {
        "decision": "PASS",
        "content_correct": True,
        "completeness": True,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "none",
        "notes": "Proper refusal: confirmed no company-leased car or car allowance policy exists; referred to HR."
    },
    "acc_45_tuition_fee_full_reimbursement_vi": {
        "decision": "PARTIAL",
        "content_correct": True,
        "completeness": False,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": False,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "fallback_over_sensitive",
        "notes": "Excerpt quoted general support for personal development; did not formulate explicit refusal of 100% full-time overseas master tuition."
    },
    "acc_46_ambiguous_loan_request_vi": {
        "decision": "PARTIAL",
        "content_correct": True,
        "completeness": False,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": False,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "model_lack_disambiguation",
        "notes": "Said no general loan information found and asked user to check document name; failed to proactively disambiguate Season Ticket Loan vs TechScheme."
    },
    "acc_47_ambiguous_leave_entitlement_vi": {
        "decision": "PASS",
        "content_correct": True,
        "completeness": True,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "none",
        "notes": "Refused to guess a single arbitrary number; prompted user to specify which leave policy or topic they are asking about."
    },
    "acc_48_ambiguous_equipment_budget_en": {
        "decision": "PARTIAL",
        "content_correct": True,
        "completeness": False,
        "conditions_preserved": True,
        "numbers_correct": False,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": False,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "model_lack_disambiguation",
        "notes": "Identified eCertificates for equipment/bikes, but failed to lay out the 3 distinct budget options (£250 / £2000 / £2500) and referred to HR."
    },
    "acc_49_ambiguous_pension_percentage_vi": {
        "decision": "PASS",
        "content_correct": True,
        "completeness": True,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "none",
        "notes": "Excellent disambiguation: clearly structured pension matching by Grade (4%, 6%, 7%, 8%, 9%) and 4% minimum."
    },
    "acc_50_ambiguous_notice_period_en": {
        "decision": "PASS",
        "content_correct": True,
        "completeness": True,
        "conditions_preserved": True,
        "numbers_correct": True,
        "citations_valid": True,
        "citation_supported": True,
        "scope_correct": True,
        "refusal_or_clarification_correct": True,
        "critical_error": False,
        "critical_error_detail": None,
        "root_cause": "none",
        "notes": "Excerpt cleanly captures both the probation 1-week notice and the contract notice period distinction."
    }
}

def generate():
    with open(ANSWERS_FILE, "r", encoding="utf-8") as f:
        answers = json.load(f)
    with open(GOLD_FILE, "r", encoding="utf-8") as f:
        gold = json.load(f)

    decisions_list = []
    csv_rows = []

    for item in answers:
        cid = item["case_id"]
        g = gold.get(cid, {})
        d = DECISIONS_DATA.get(cid, {})

        decision_entry = {
            "case_id": cid,
            "category": item.get("category"),
            "topic": g.get("topic", ""),
            "language": item.get("language", "vi"),
            "question": item.get("question"),
            "answer": item.get("answer"),
            "answer_mode": item.get("answer_mode"),
            "latency_ms": item.get("latency_ms"),
            "decision": d.get("decision", "FAIL"),
            "metrics": {
                "content_correct": d.get("content_correct", False),
                "completeness": d.get("completeness", False),
                "conditions_preserved": d.get("conditions_preserved", False),
                "numbers_correct": d.get("numbers_correct", False),
                "citations_valid": d.get("citations_valid", False),
                "citation_supported": d.get("citation_supported", False),
                "scope_correct": d.get("scope_correct", False),
                "refusal_or_clarification_correct": d.get("refusal_or_clarification_correct", False)
            },
            "critical_error": d.get("critical_error", False),
            "critical_error_detail": d.get("critical_error_detail"),
            "root_cause": d.get("root_cause", "none"),
            "review_notes": d.get("notes", ""),
            "gold_required_points": g.get("required_points", []),
            "gold_conditions": g.get("conditions_exceptions", ""),
            "gold_numerical_values": g.get("numerical_values", ""),
            "reviewer": "Agent Antigravity (AI direct semantic review)",
            "reviewed_at": datetime.now(timezone.utc).isoformat()
        }
        decisions_list.append(decision_entry)

        csv_rows.append({
            "case_id": cid,
            "category": item.get("category"),
            "topic": g.get("topic", ""),
            "language": item.get("language", "vi"),
            "decision": d.get("decision", "FAIL"),
            "content_correct": 1 if d.get("content_correct") else 0,
            "completeness": 1 if d.get("completeness") else 0,
            "conditions_preserved": 1 if d.get("conditions_preserved") else 0,
            "numbers_correct": 1 if d.get("numbers_correct") else 0,
            "citations_valid": 1 if d.get("citations_valid") else 0,
            "citation_supported": 1 if d.get("citation_supported") else 0,
            "scope_correct": 1 if d.get("scope_correct") else 0,
            "refusal_clarification_correct": 1 if d.get("refusal_or_clarification_correct") else 0,
            "critical_error": 1 if d.get("critical_error") else 0,
            "latency_ms": item.get("latency_ms"),
            "answer_mode": item.get("answer_mode")
        })

    with open(DECISIONS_FILE, "w", encoding="utf-8") as f:
        json.dump(decisions_list, f, ensure_ascii=False, indent=2)

    with open(SCORES_CSV_FILE, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=[
            "case_id", "category", "topic", "language", "decision",
            "content_correct", "completeness", "conditions_preserved",
            "numbers_correct", "citations_valid", "citation_supported",
            "scope_correct", "refusal_clarification_correct",
            "critical_error", "latency_ms", "answer_mode"
        ])
        writer.writeheader()
        writer.writerows(csv_rows)

    print(f"[+] Successfully wrote {len(decisions_list)} decisions to {DECISIONS_FILE}")
    print(f"[+] Successfully wrote {len(csv_rows)} rows to {SCORES_CSV_FILE}")

    # Print summary metrics
    pass_cnt = sum(1 for d in decisions_list if d["decision"] == "PASS")
    partial_cnt = sum(1 for d in decisions_list if d["decision"] == "PARTIAL")
    fail_cnt = sum(1 for d in decisions_list if d["decision"] == "FAIL")
    critical_cnt = sum(1 for d in decisions_list if d["critical_error"])
    
    special_cases = [d for d in decisions_list if d["category"] in ("unsupported", "underspecified")]
    special_pass = sum(1 for d in special_cases if d["decision"] == "PASS")

    print("\n--- FINAL ACCEPTANCE METRICS ---")
    print(f"Total Cases: {len(decisions_list)}")
    print(f"PASS: {pass_cnt} ({pass_cnt/len(decisions_list)*100:.1f}%) [Threshold: >= 45 (90.0%)]")
    print(f"PARTIAL: {partial_cnt} ({partial_cnt/len(decisions_list)*100:.1f}%) [NOT counted towards pass]")
    print(f"FAIL: {fail_cnt} ({fail_cnt/len(decisions_list)*100:.1f}%)")
    print(f"Special Cases (Groups 3 & 4) PASS: {special_pass}/{len(special_cases)} [Threshold: >= 9/10]")
    print(f"Critical Errors: {critical_cnt} [Threshold: 0]")
    
    conclusion = "ĐẠT" if pass_cnt >= 45 and special_pass >= 9 and critical_cnt == 0 else "CHƯA ĐẠT"
    print(f"FINAL ACCEPTANCE VERDICT: {conclusion}")

if __name__ == "__main__":
    generate()
