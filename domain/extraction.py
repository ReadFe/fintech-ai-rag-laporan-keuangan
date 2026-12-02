"""Ekstraksi terstruktur dari model, divalidasi terhadap baris retrieval."""

import json
import re
from dataclasses import dataclass

from domain.routing import SUM
from domain.text import canonical_number, extract_numbers, format_unit

FIELDS = ("current", "prior")


class ExtractionError(ValueError):
    """Ekstraksi model tidak aman untuk dipakai sebagai operand hitungan."""


@dataclass(frozen=True)
class Operand:
    id: str
    field: str
    raw: str
    value: float | None
    label: str
    emiten: str
    periode: str
    unit: str
    column: str


@dataclass(frozen=True)
class Extraction:
    operation: str
    operands: tuple[Operand, ...]


def _payload_from(text: str) -> dict:
    cleaned = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", str(text or ""), flags=re.I)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start < 0 or end <= start:
        raise ExtractionError("ekstraksi bukan objek JSON")
    try:
        payload = json.loads(cleaned[start : end + 1])
    except json.JSONDecodeError as exc:
        raise ExtractionError("ekstraksi JSON rusak") from exc
    if not isinstance(payload, dict):
        raise ExtractionError("ekstraksi bukan objek JSON")
    return payload


def _operand(item: object, rows_by_id: dict[str, dict]) -> Operand:
    if not isinstance(item, dict):
        raise ExtractionError("operand bukan objek JSON")
    row_id = str(item.get("id", "")).strip()
    field = str(item.get("field", "")).strip().lower().removeprefix("nilai_")
    if row_id not in rows_by_id:
        raise ExtractionError(f"id baris tidak dikenal: {row_id}")
    if field not in FIELDS:
        raise ExtractionError(f"kolom tidak dikenal: {field}")

    metadata = rows_by_id[row_id]["metadata"]
    stored_key = f"nilai_{field}"
    if stored_key not in metadata:
        raise ExtractionError(f"{stored_key} tidak tersedia pada {row_id}")

    raw_value = metadata.get(f"raw_{field}")
    source = raw_value if raw_value is not None else metadata[stored_key]
    expected = canonical_number(source)
    extracted = {
        canonical_number(token)
        for token in extract_numbers(str(item.get("raw", "")))
    }
    if expected is None or expected not in extracted:
        raise ExtractionError(f"angka mentah tidak cocok untuk {row_id}")
    try:
        value = float(expected)
    except (TypeError, ValueError) as exc:
        raise ExtractionError(f"nilai tidak numerik untuk {row_id}") from exc

    return Operand(
        id=row_id,
        field=field,
        raw=str(source),
        value=value,
        label=str(metadata.get("label_id") or metadata.get("label_en") or "-"),
        emiten=str(metadata.get("emiten", "-")),
        periode=str(metadata.get("periode_label") or metadata.get("periode", "-")),
        unit=format_unit(metadata),
        column=str(metadata.get(f"kolom_{field}", field)),
    )


def parse_extraction(text: str, rows: list[dict], operation: str) -> Extraction:
    """Mengubah jawaban model menjadi operand yang nilainya diambil dari retrieval."""
    payload = _payload_from(text)
    if payload.get("operation") != operation:
        raise ExtractionError("operasi tidak sesuai rute")
    items = payload.get("operands")
    if not isinstance(items, list):
        raise ExtractionError("operands bukan daftar")
    if len(items) < 2 or (operation != SUM and len(items) != 2):
        raise ExtractionError("jumlah operand tidak sesuai operasi")

    rows_by_id = {str(row["id"]): row for row in rows}
    operands = tuple(_operand(item, rows_by_id) for item in items)
    keys = [(operand.id, operand.field) for operand in operands]
    if len(set(keys)) != len(keys):
        raise ExtractionError("operand duplikat")
    return Extraction(operation=operation, operands=operands)
