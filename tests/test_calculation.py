import pytest

from domain.calculation import CalculationError, compute, describe_result
from domain.extraction import Operand


def operand(value, *, emiten="BBCA", field="current", label="Laba bersih", raw=None):
    return Operand(
        id=f"{emiten.lower()}-{field}",
        field=field,
        raw=raw or str(value),
        value=value,
        label=label,
        emiten=emiten,
        periode="Q3-2026",
        unit="juta IDR",
        column="2026-09-30",
    )


def test_compute_difference_memakai_pandas():
    result = compute(
        "difference", [operand(45_215_827), operand(30_000_000, emiten="BBRI")]
    )

    assert result.value == 15_215_827
    assert result.formatted == "15.215.827"
    assert result.unit == "juta IDR"
    assert result.comparison == "operand pertama lebih besar"
    assert "15.215.827" in describe_result(result)


def test_compute_percent_change_menghasilkan_persentase():
    result = compute(
        "percent_change",
        [operand(110, field="current"), operand(100, field="prior")],
    )

    assert result.value == pytest.approx(10.0)
    assert result.formatted == "10"
    assert "%" in describe_result(result)


def test_compute_percent_change_menukar_urutan_prior_current():
    result = compute(
        "percent_change",
        [operand(100, field="prior"), operand(110, field="current")],
    )

    assert result.value == pytest.approx(10.0)


def test_compute_ratio_dan_sum():
    ratio = compute("ratio", [operand(200), operand(50, emiten="BBRI")])
    total = compute("sum", [operand(200), operand(50, emiten="BBRI")])

    assert ratio.value == pytest.approx(4.0)
    assert total.value == pytest.approx(250.0)
    assert "kali" in describe_result(ratio)
    assert "250" in describe_result(total)


@pytest.mark.parametrize(
    "operation, values",
    [
        ("ratio", [100, 0]),
        ("percent_change", [100, 0]),
    ],
)
def test_compute_menolak_pembagian_nol(operation, values):
    with pytest.raises(CalculationError):
        compute(operation, [operand(values[0]), operand(values[1], emiten="BBRI")])


def test_compute_menolak_operand_kurang_dari_dua():
    with pytest.raises(CalculationError):
        compute("difference", [operand(100)])


def test_compute_menolak_nilai_tidak_numerik():
    with pytest.raises(CalculationError):
        compute("difference", [operand(None), operand(100)])
