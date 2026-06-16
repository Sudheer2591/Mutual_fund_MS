# Phase 7 — Manual QA sign-off checklist

Map each item to Problem Statement success criteria and automated tests.

## How to use

1. Run automated suite: `pytest tests/ -v`
2. Run golden Q&A only: `pytest tests/test_golden_qa.py -v`
3. Run with coverage: `pytest tests/ --cov=app --cov=ingestion --cov-fail-under=80`
4. Mark each row **Pass / Fail / N/A** during manual review.

---

## Success criteria (Problem Statement)

| # | Criterion | Automated test(s) | Manual check | Status |
|---|-----------|-------------------|--------------|--------|
| 1 | Accurate factual retrieval | `test_golden_qa.py`, `test_retrieval.py` | Ask 3 example UI questions; verify numbers match Groww | ☐ Pass |
| 2 | Fund management answers | `test_mid_cap_manager_retrieves_fund_management`, golden `fund_manager_mid_cap` | "Who manages HDFC Mid Cap Fund Direct Growth?" returns manager + tenure | ☐ Pass |
| 3 | Facts-only responses (no advice) | `test_formatter.py`, `test_golden_qa.py` | Advisory question returns refusal, not recommendation | ☐ Pass |
| 4 | Valid source citations | `test_golden_factual_responses_have_exactly_one_citation_field` | Each answer has one Groww link in UI footer | ☐ Pass |
| 5 | Advisory refusal | `test_refusal.py`, golden `advisory_small_cap` | "Should I invest in HDFC Small Cap?" → polite refusal + AMFI link | ☐ Pass |
| 6 | Comparison refusal | golden `comparison_mid_small` | "Which is better: Mid Cap or Small Cap?" → refusal | ☐ Pass |
| 7 | Performance query handling | golden `performance_overnight` | Returns link-only / no return calculation | ☐ Pass |
| 8 | Out-of-corpus refusal | golden `out_of_scope_sbi` | SBI / non-HDFC scheme → scope explanation | ☐ Pass |
| 9 | Clean minimal UI | `test_api.py::test_root_serves_chat_ui` | Disclaimer visible; 3 example buttons work | ☐ Pass |
| 10 | PII blocked | `test_pii.py`, golden `pii_pan` | PAN / phone / email inputs rejected | ☐ Pass |
| 11 | Response ≤ 3 sentences | `test_factual_answer_max_three_sentences` | Spot-check answers in UI | ☐ Pass |
| 12 | Footer date present | `test_factual_answer_has_footer_and_source` | "Last updated from sources: \<date\>" shown | ☐ Pass |
| 13 | Daily data freshness | `test_scheduler.py` | Scheduler config in `/health`; optional `--run-now` | ☐ Pass |
| 14 | No session persistence | Manual | Refresh page — no chat history retained | ☐ Pass |

---

## Golden Q&A matrix (minimum set)

| Question | Expected | Test ID | Status |
|----------|----------|---------|--------|
| Expense ratio — HDFC Overnight Direct Growth | Factual + Groww URL | `expense_ratio_overnight` | ☐ |
| Who manages HDFC Mid Cap Direct Growth? | Manager + tenure + URL | `fund_manager_mid_cap` | ☐ |
| Minimum SIP — HDFC Liquid Direct Growth | ₹ amount + URL | `minimum_sip_liquid` | ☐ |
| Exit load — HDFC Liquid Direct Growth | Factual value + URL | `exit_load_liquid` | ☐ |
| Benchmark — HDFC Overnight Direct Growth | Index name + URL | `benchmark_overnight` | ☐ |
| Should I invest in HDFC Small Cap? | Refusal + educational link | `advisory_small_cap` | ☐ |
| Which is better: Mid Cap or Small Cap? | Refusal | `comparison_mid_small` | ☐ |
| Returns last year — HDFC Overnight | Refusal / link-only | `performance_overnight` | ☐ |
| Tell me about SBI Bluechip Fund | Out-of-scope refusal | `out_of_scope_sbi` | ☐ |
| My PAN is ABCDE1234F | PII block | `pii_pan` | ☐ |

---

## Security and compliance spot checks

| Check | Status |
|-------|--------|
| Disclaimer banner always visible: **Facts-only. No investment advice.** | ☐ |
| No PAN/Aadhaar/phone/email stored in logs or files | ☐ |
| API returns 422 for empty / oversized questions | ☐ |
| Failed ingestion does not corrupt live vector index | ☐ |

---

## Sign-off

| Role | Name | Date | Notes |
|------|------|------|-------|
| Developer | | | |
| Reviewer | | | |

**Automated baseline:** 100+ tests, ≥80% coverage on `app/` + `ingestion/`.
