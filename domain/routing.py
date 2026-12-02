"""Router deterministik untuk pertanyaan laporan keuangan yang butuh perhitungan."""

import re

DIFFERENCE = "difference"
PERCENT_CHANGE = "percent_change"
RATIO = "ratio"
SUM = "sum"

OPERATIONS = (DIFFERENCE, PERCENT_CHANGE, RATIO, SUM)

ROUTES = (
    (
        re.compile(
            r"\b(?:persentase|persen|pertumbuhan|growth|kenaikan|penurunan)\b|(?<!\w)%",
            re.IGNORECASE,
        ),
        PERCENT_CHANGE,
    ),
    (re.compile(r"\b(?:rasio|nisbah|dibagi)\b", re.IGNORECASE), RATIO),
    (
        re.compile(r"\b(?:jumlahkan|ditambahkan|total gabungan|gabungkan)\b", re.IGNORECASE),
        SUM,
    ),
    (
        re.compile(
            r"\bselisih\b|\b(?:lebih|kurang)\s+(?:besar|tinggi|rendah|kecil|banyak|sedikit)\b"
            r"|\b(?:banding(?:kan)?|vs\.?|versus)\b|\bmana yang\b",
            re.IGNORECASE,
        ),
        DIFFERENCE,
    ),
)


def route_operation(query: str) -> str | None:
    """Menentukan operasi matematika dari pertanyaan tanpa bantuan model."""
    text = (query or "").strip()
    if not text:
        return None
    for pattern, operation in ROUTES:
        if pattern.search(text):
            return operation
    return None
