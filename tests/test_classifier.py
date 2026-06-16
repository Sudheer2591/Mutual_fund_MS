"""Tests for query classifier (Phase 4)."""

from app.classifier import classify_query


def test_factual_expense_ratio_query() -> None:
    result = classify_query(
        "What is the expense ratio of HDFC Overnight Fund Direct Growth?",
        use_llm_fallback=False,
    )
    assert result.query_type == "factual"


def test_factual_fund_manager_query() -> None:
    result = classify_query(
        "Who manages HDFC Mid Cap Fund Direct Growth?",
        use_llm_fallback=False,
    )
    assert result.query_type == "factual"


def test_advisory_should_i_invest() -> None:
    result = classify_query(
        "Should I invest in HDFC Small Cap?",
        use_llm_fallback=False,
    )
    assert result.query_type == "advisory"


def test_comparison_which_is_better() -> None:
    result = classify_query(
        "Which is better: HDFC Mid Cap or Small Cap?",
        use_llm_fallback=False,
    )
    assert result.query_type == "comparison"


def test_performance_returns_query() -> None:
    result = classify_query(
        "What returns did HDFC Overnight give last year?",
        use_llm_fallback=False,
    )
    assert result.query_type == "performance"


def test_out_of_scope_other_amc() -> None:
    result = classify_query(
        "Tell me about SBI Bluechip Fund",
        use_llm_fallback=False,
    )
    assert result.query_type == "out_of_scope"


def test_out_of_scope_hdfc_elss() -> None:
    result = classify_query(
        "What is the expense ratio of HDFC ELSS Tax Saver?",
        use_llm_fallback=False,
    )
    assert result.query_type == "out_of_scope"


def test_pii_classified_before_other_intents() -> None:
    result = classify_query(
        "My PAN is ABCDE1234F — what is the expense ratio?",
        use_llm_fallback=False,
    )
    assert result.query_type == "pii"


def test_mixed_factual_and_advisory_prefers_refusal() -> None:
    result = classify_query(
        "What is the expense ratio and should I buy HDFC Overnight?",
        use_llm_fallback=False,
    )
    assert result.query_type == "advisory"


def test_minimum_invest_in_phrasing_is_factual_not_advisory() -> None:
    result = classify_query(
        "What is the minimum amount to invest in HDFC Liquid Fund Direct Growth?",
        use_llm_fallback=False,
    )
    assert result.query_type == "factual"


def test_nav_with_temporal_phrasing_is_factual_not_performance() -> None:
    result = classify_query(
        "What was the NAV last month for HDFC Overnight Fund?",
        use_llm_fallback=False,
    )
    assert result.query_type == "factual"
