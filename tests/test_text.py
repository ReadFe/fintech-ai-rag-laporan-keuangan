import pytest

from domain.text import (
    build_search_text,
    canonical_number,
    canonical_values,
    extract_numbers,
    extract_tickers,
    number_variants,
    tokenize,
)


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("45.215.827", "45215827"),
        ("45,215,827", "45215827"),
        ("45215827", "45215827"),
        ("(2.597.977)", "-2597977"),
        ("2.597,977", "2597.977"),
        ("2,597.977", "2597.977"),
        ("1.5", "1.5"),
        ("1,5", "1.5"),
    ],
)
def test_canonical_number(raw, expected):
    assert canonical_number(raw) == expected


def test_canonical_number_rejects_mixed_text():
    assert canonical_number("Q3-2026") is None
    assert canonical_number("laba") is None


def test_extract_numbers():
    assert extract_numbers("laba BBCA 45.215.827 dan 45,215,827") == [
        "45215827",
        "45215827",
    ]


def test_extract_tickers():
    assert extract_tickers(
        "laba bbca dan bbri 45.215.827", ["BBCA", "BBRI", "BMRI"]
    ) == ["BBCA", "BBRI"]


def test_canonical_values():
    assert canonical_values(
        {
            "nilai_current": 45215827,
            "nilai_prior": -2597977,
            "raw_current": "45,215,827",
        }
    ) == {"45215827", "-2597977"}


def test_tokenize_preserves_codes_and_numbers():
    assert tokenize("Laba BBCA 45.215.827") == ["LABA", "BBCA", "45215827"]


def test_number_variants():
    variants = number_variants(45215827, "45,215,827")
    assert "45215827" in variants
    assert "45.215.827" in variants
    assert "45,215,827" in variants


def test_build_search_text_contains_all_signals():
    text = build_search_text(
        {
            "emiten": "BBCA",
            "label_id": "Laba induk",
            "nilai_current": 45215827,
            "raw_current": "45,215,827",
        }
    )
    assert "BBCA" in text
    assert "Laba induk" in text
    assert "45215827" in text
    assert "45.215.827" in text
