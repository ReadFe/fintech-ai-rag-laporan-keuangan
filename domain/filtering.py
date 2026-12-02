"""Aturan filter metadata dan penyimpulan emiten dari pertanyaan."""

from domain.text import extract_tickers

FILTER_KEYS = ("emiten", "tipe", "periode_label", "seksi", "row_type")


def as_values(value) -> list[str]:
    """Menyamakan filter skalar maupun urutan nilai menjadi daftar string."""
    if isinstance(value, (list, tuple, set)):
        return [str(item) for item in value if item not in (None, "")]
    if value in (None, ""):
        return []
    return [str(value)]


def matches_filters(metadata: dict, filters: dict | None) -> bool:
    """Memeriksa metadata chunk terhadap filter aplikasi."""
    for key in FILTER_KEYS:
        values = as_values((filters or {}).get(key))
        if values and str(metadata.get(key, "")) not in values:
            return False
    return True


def infer_filters(
    query: str, filters: dict | None, known: list[str] | set[str]
) -> dict:
    """Menambahkan filter emiten jika pertanyaan menyebut ticker yang dikenal."""
    effective = dict(filters or {})
    if not as_values(effective.get("emiten")):
        tickers = extract_tickers(query, known)
        if tickers:
            effective["emiten"] = tickers
    return effective
