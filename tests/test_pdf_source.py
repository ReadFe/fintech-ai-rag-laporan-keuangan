import pytest

from repositories.pdf_source import normalize_number


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("7.654.321", 7_654_321),
        ("7,654,321", 7_654_321),
        ("7654321", 7_654_321),
        ("(60.000.000)", -60_000_000),
        ("(60,000,000)", -60_000_000),
        ("1.234,56", 1234.56),
        ("1,234.56", 1234.56),
        ("0", 0),
    ],
)
def test_normalize_number_mendukung_pemisah_ribuan_titik_dan_koma(raw, expected):
    assert normalize_number(raw) == expected


@pytest.mark.parametrize("raw", [None, "", "-", "bukan angka"])
def test_normalize_number_menolak_nilai_bukan_angka(raw):
    assert normalize_number(raw) is None
