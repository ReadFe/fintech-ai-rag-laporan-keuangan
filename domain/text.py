"""Aturan teks dan angka yang dipakai oleh chunking maupun retrieval."""

import re

NUMBER_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9])[+-]?\(?\d[\d.,\s]*\d\)?|\d")
TOKEN_RE = re.compile(r"[A-Za-z]+|\d[\d.,\s]*\d|\d")
TICKER_RE = re.compile(r"\b[A-Za-z]{2,5}\b")


def canonical_number(raw: str | int | float | None) -> str | None:
    """Mengubah berbagai format angka menjadi token kanonik tanpa pemisah ribuan."""
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None

    negative = text.startswith("-") or (text.startswith("(") and text.endswith(")"))
    text = text.strip("()").lstrip("+-").strip()
    text = re.sub(r"\s+", "", text)
    if not re.fullmatch(r"[\d.,]+", text):
        return None

    if "." in text and "," in text:
        decimal_sep = "." if text.rfind(".") > text.rfind(",") else ","
        thousands_sep = "," if decimal_sep == "." else "."
        text = text.replace(thousands_sep, "").replace(decimal_sep, ".")
    elif "," in text:
        parts = text.split(",")
        if len(parts) == 2 and len(parts[1]) not in (0, 3):
            text = text.replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "." in text:
        parts = text.split(".")
        if len(parts) == 2 and len(parts[1]) not in (0, 3):
            pass
        else:
            text = text.replace(".", "")

    if "." in text:
        whole, fraction = text.split(".", 1)
        whole = whole.lstrip("0") or "0"
        fraction = fraction.rstrip("0")
        text = f"{whole}.{fraction}" if fraction else whole
    else:
        text = text.lstrip("0") or "0"

    return f"-{text}" if negative and text != "0" else text


def extract_numbers(query: str) -> list[str]:
    """Mengambil token angka kanonik dari teks pertanyaan."""
    results = []
    for match in NUMBER_TOKEN_RE.finditer(query or ""):
        canonical = canonical_number(match.group(0))
        if canonical is not None:
            results.append(canonical)
    return results


def extract_tickers(query: str, known_tickers: list[str] | set[str]) -> list[str]:
    """Mendeteksi ticker yang dikenal dari teks pertanyaan."""
    known = {ticker.upper() for ticker in known_tickers}
    return sorted(
        {
            token.upper()
            for token in TICKER_RE.findall(query or "")
            if token.upper() in known
        }
    )


def format_amount(value: int | float) -> str:
    """Memformat angka dengan pemisah ribuan Indonesia."""
    text = f"{value:,.2f}".rstrip("0").rstrip(".")
    if "." in text:
        whole, decimal = text.split(".")
        return f"{whole.replace(',', '.')},{decimal}"
    return text.replace(",", ".")


def format_unit(metadata: dict) -> str:
    """Menggabungkan satuan dan mata uang metadata menjadi satu label."""
    raw_unit = str(metadata.get("unit", ""))
    currency = str(metadata.get("currency", ""))
    if currency and currency in raw_unit:
        return raw_unit
    return " ".join(part for part in (raw_unit, currency) if part)


def number_variants(value: int | float | None, raw: str | None = None) -> list[str]:
    """Menghasilkan semua variasi teks angka yang perlu diindeks."""
    variants: set[str] = set()
    canonical = canonical_number(value)
    if canonical is not None:
        variants.add(canonical)
    raw_canonical = canonical_number(raw)
    if raw_canonical is not None:
        variants.add(raw_canonical)
    if raw:
        variants.add(raw.strip())
    if value is not None:
        formatted = format_amount(value)
        variants.add(formatted)
        variants.add(f"({formatted})" if value < 0 else formatted)
        variants.add(str(value))
    return sorted(variants)


def canonical_values(metadata: dict) -> set[str]:
    """Mengambil semua nilai angka kanonik dari metadata chunk."""
    values = set()
    for key in ("nilai_current", "nilai_prior", "raw_current", "raw_prior"):
        canonical = canonical_number(metadata.get(key))
        if canonical is not None:
            values.add(canonical)
    return values


def tokenize(text: str | None) -> list[str]:
    """Tokenisasi BM25 yang mempertahankan angka dan kode saham."""
    tokens = []
    for match in TOKEN_RE.finditer(text or ""):
        raw = match.group(0)
        if raw[0].isdigit():
            canonical = canonical_number(raw)
            if canonical is not None:
                tokens.append(canonical)
                continue
        tokens.append(raw.upper())
    return tokens


def build_search_text(metadata: dict) -> str:
    """Menyusun teks khusus indeks keyword dari metadata chunk."""
    parts = []
    for key in (
        "emiten",
        "entity",
        "doc_id",
        "periode",
        "periode_label",
        "tipe",
        "tipe_label",
        "label_id",
        "label_en",
        "seksi",
        "seksi_en",
        "kolom_current",
        "kolom_prior",
    ):
        value = metadata.get(key)
        if value not in (None, ""):
            parts.append(str(value))
    for value_key, raw_key in (
        ("nilai_current", "raw_current"),
        ("nilai_prior", "raw_prior"),
    ):
        if value_key in metadata:
            parts.extend(number_variants(metadata[value_key], metadata.get(raw_key)))
    return " ".join(dict.fromkeys(parts))
