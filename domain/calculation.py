"""Backend perhitungan deterministik berbasis pandas untuk rute komparatif."""

from dataclasses import asdict, dataclass

import pandas as pd

from domain.routing import DIFFERENCE, PERCENT_CHANGE, RATIO, SUM
from domain.text import format_amount

OPERATIONS = (DIFFERENCE, PERCENT_CHANGE, RATIO, SUM)


class CalculationError(ValueError):
    """Operand tidak cukup atau perhitungan tidak dapat dilakukan."""


@dataclass(frozen=True)
class CalculationResult:
    operation: str
    value: float
    formatted: str
    unit: str
    comparison: str | None
    inputs: tuple[dict, ...]


def _ordered(operation: str, operands: tuple) -> tuple:
    if (
        operation == PERCENT_CHANGE
        and len(operands) == 2
        and operands[0].field == "prior"
        and operands[1].field == "current"
    ):
        return (operands[1], operands[0])
    return tuple(operands)


def compute(operation: str, operands: tuple) -> CalculationResult:
    """Menghitung satu operasi dari nilai operand yang sudah terverifikasi."""
    if operation not in OPERATIONS:
        raise CalculationError(f"operasi tidak dikenal: {operation}")
    ordered = _ordered(operation, operands)
    if len(ordered) < 2:
        raise CalculationError("operand kurang dari dua")

    frame = pd.DataFrame([asdict(operand) for operand in ordered])
    values = pd.to_numeric(frame["value"], errors="coerce")
    if values.isna().any():
        raise CalculationError("nilai operand tidak numerik")
    numbers = values.astype("float64")
    left = float(numbers.iloc[0])
    right = float(numbers.iloc[1])

    comparison = None
    if operation == DIFFERENCE:
        value = abs(left - right)
        comparison = (
            "operand pertama lebih besar"
            if left > right
            else "operand kedua lebih besar" if right > left else "sama besar"
        )
        unit = ordered[0].unit
    elif operation == PERCENT_CHANGE:
        if right == 0:
            raise CalculationError("nilai awal nol tidak dapat dipakai sebagai pembagi")
        value = (left - right) / abs(right) * 100
        unit = "%"
    elif operation == RATIO:
        if right == 0:
            raise CalculationError("pembagi nol")
        value = left / right
        unit = "kali"
    else:
        value = float(numbers.sum())
        unit = ordered[0].unit

    inputs = tuple(
        {
            "id": operand.id,
            "label": operand.label,
            "emiten": operand.emiten,
            "periode": operand.periode,
            "field": operand.field,
            "formatted": format_amount(float(operand.value)),
            "raw": operand.raw,
            "unit": operand.unit,
        }
        for operand in ordered
    )
    return CalculationResult(
        operation=operation,
        value=value,
        formatted=format_amount(value),
        unit=unit,
        comparison=comparison,
        inputs=inputs,
    )


def describe_result(result: CalculationResult) -> str:
    """Menyajikan hasil backend sebagai teks faktual untuk prompt narasi."""
    lines = [
        "HASIL PERHITUNGAN DARI BACKEND (sudah final, jangan dihitung ulang):",
        f"OPERASI: {result.operation}",
        f"NILAI: {result.formatted} {result.unit}".strip(),
    ]
    if result.comparison:
        lines.append(f"PERBANDINGAN: {result.comparison}")
    lines.append("INPUT:")
    for item in result.inputs:
        lines.append(
            "- "
            + " | ".join(
                (
                    f"id={item['id']}",
                    f"label={item['label']}",
                    f"emiten={item['emiten']}",
                    f"periode={item['periode']}",
                    f"{item['field']}={item['formatted']} {item['unit']}",
                    f"raw={item['raw']}",
                )
            )
        )
    return "\n".join(lines)
