"""Adapter PDF: membaca laporan keuangan IDX menjadi dokumen terstruktur."""

import re
from pathlib import Path

import pdfplumber

import settings
from domain.text import canonical_number

SCOPE_TITLES = {
    "neraca": {
        "title_id": "Neraca / Laporan Posisi Keuangan",
        "title_en": "Statement of Financial Position",
    },
    "laba_rugi": {
        "title_id": "Laporan Laba Rugi",
        "title_en": "Statement of Profit or Loss",
    },
    "arus_kas": {
        "title_id": "Laporan Arus Kas",
        "title_en": "Statement of Cash Flows",
    },
}

MONTHS = {
    "january": 1,
    "february": 2,
    "march": 3,
    "april": 4,
    "may": 5,
    "june": 6,
    "july": 7,
    "august": 8,
    "september": 9,
    "october": 10,
    "november": 11,
    "december": 12,
}

CODE_RE = re.compile(r"^\s*\[([0-9A-Za-z_]+)\]")
TICKER_RE = re.compile(
    r"FinancialStatement-\d{4}-[IVX]+-([A-Z]{2,5})(?:\s*\(\d+\))?\.pdf$"
)
ENTITY_RE = re.compile(r"Nama Emiten\s+(.+?)\s+Kode Emiten", re.S)
PERIOD_RE = re.compile(
    r"periode\s+\d+\s+Bulan\s+yang\s+berakhir\s+pada\s+(\d{2}/\d{2}/\d{4})",
    re.I | re.S,
)
DATE_RE = re.compile(
    r"(\d{1,2})\s+"
    r"(January|February|March|April|May|June|July|August|September|October|November|December)"
    r"\s+(\d{4})",
    re.I,
)
NUMBER_RE = re.compile(r"^[\(\-]?[\d.,]+[\)]?$")


def scope_for_code(code: str) -> str | None:
    """Memetakan kode statement IDX ke scope laporan keuangan."""
    if code.startswith("42"):
        return "neraca"
    if code.startswith("43"):
        return "laba_rugi"
    if code.startswith("45"):
        return "arus_kas"
    return None


def is_number(text: str) -> bool:
    """Memeriksa apakah token teks berupa angka, termasuk format akuntansi."""
    return bool(NUMBER_RE.fullmatch(text)) and any(char.isdigit() for char in text)


def cluster(values: list[float], tolerance: float = 1.0) -> list[float]:
    """Mengelompokkan posisi numerik yang berdekatan dan mengembalikan titik tengahnya."""
    values = sorted(values)
    groups = []
    for value in values:
        if not groups or value - groups[-1][-1] > tolerance:
            groups.append([value])
        else:
            groups[-1].append(value)
    return [sum(group) / len(group) for group in groups]


def to_iso_date(value: str) -> str:
    """Mengubah tanggal dd/mm/yyyy menjadi format ISO yyyy-mm-dd."""
    day, month, year = value.split("/")
    return f"{year}-{month}-{day}"


def find_date_before_label(text: str, label: str) -> str | None:
    """Mengambil tanggal yang ditulis tepat sebelum label Inggris pada halaman metadata."""
    match = re.search(
        r"(January|February|March|April|May|June|July|August|September|October|November|December)"
        + r"\s+(\d{1,2}),\s+(\d{4})\s+"
        + label,
        text,
        re.I,
    )
    if not match:
        return None
    month, day, year = match.groups()
    return f"{year}-{MONTHS[month.lower()]:02d}-{int(day):02d}"


def extract_header_dates(text: str) -> list[str]:
    """Mengambil tanggal header statement untuk menentukan kolom nilai."""
    dates = []
    for match in DATE_RE.finditer(text):
        day, month, year = match.groups()
        dates.append(f"{year}-{MONTHS[month.lower()]:02d}-{int(day):02d}")
    return dates


def document_metadata(
    path: Path, first_page_text: str, second_page_text: str
) -> dict:
    """Menyusun metadata dokumen dari nama file dan dua halaman pertama PDF."""
    ticker_match = TICKER_RE.search(path.name)
    entity_match = ENTITY_RE.search(first_page_text)
    period_match = PERIOD_RE.search(first_page_text)

    ticker = ticker_match.group(1) if ticker_match else None
    current_period = find_date_before_label(second_page_text, r"Current period end date")
    prior_year = find_date_before_label(second_page_text, r"Prior year end date")
    prior_period = find_date_before_label(second_page_text, r"Prior period end date")
    period = to_iso_date(period_match.group(1)) if period_match else current_period
    unit_match = re.search(
        r"Pembulatan yang digunakan\s+(Jutaan / In Million)", second_page_text
    )

    doc_id = (
        f"{ticker.lower()}-{period}"
        if ticker and period
        else path.stem.replace(" ", "-").lower()
    )

    return {
        "doc_id": doc_id,
        "file": path.name,
        "ticker": ticker,
        "entity": entity_match.group(1).strip() if entity_match else None,
        "period": period,
        "period_prior_year": prior_year,
        "period_prior": prior_period,
        "currency": "IDR",
        "unit": "juta IDR" if unit_match else None,
        "scale": 1_000_000 if unit_match else None,
    }


def normalize_number(raw: str | None) -> int | float | None:
    """Mengubah nilai mentah PDF menjadi angka Python; kurung berarti negatif."""
    if not raw:
        return None
    canonical = canonical_number(raw)
    if canonical is None:
        return None
    value = float(canonical)
    return int(value) if value == int(value) else value


def table_bounds(page: pdfplumber.page.Page, has_header: bool) -> tuple[float, float] | None:
    """Menentukan batas vertikal area tabel berdasarkan garis horizontal yang lebar."""
    horizontal = [edge for edge in page.edges if edge["orientation"] == "h"]
    boundaries = [
        edge["top"]
        for edge in horizontal
        if (edge["x1"] - edge["x0"]) > 110
        and (edge["x0"] < 60 or edge["x1"] > 540)
    ]
    if not boundaries:
        return None
    return (min(boundaries) if has_header else 0.0), max(boundaries)


def group_cells(tokens: list[dict]) -> list[list[dict]]:
    """Menggabungkan token angka yang masih berada dalam satu sel."""
    tokens = sorted(tokens, key=lambda word: (round(word["top"], 1), word["x0"]))
    cells = []
    for word in tokens:
        if not cells:
            cells.append([word])
            continue
        previous = cells[-1][-1]
        same_line = abs(word["top"] - previous["top"]) < 3
        gap = word["x0"] - previous["x1"]
        if same_line and gap <= 12:
            cells[-1].append(word)
        else:
            cells.append([word])
    return cells


def parse_page_rows(page: pdfplumber.page.Page, has_header: bool) -> list[dict]:
    """Mem-parsing satu halaman menjadi baris label dan nilai."""
    bounds = table_bounds(page, has_header)
    if not bounds:
        return []

    top, bottom = bounds
    horizontal = [edge for edge in page.edges if edge["orientation"] == "h"]
    row_edges = [
        edge["top"]
        for edge in horizontal
        if (edge["x1"] - edge["x0"]) > 110
        and (edge["x0"] < 60 or edge["x1"] > 540)
        and top - 1 <= edge["top"] <= bottom + 1
    ]
    boundaries = cluster(row_edges, 1.0)
    if boundaries and boundaries[0] > top + 1:
        boundaries.insert(0, top)

    words = [
        word
        for word in page.extract_words()
        if word["top"] >= top - 1 and word["top"] <= bottom + 1
    ]
    numeric_words = [word for word in words if is_number(word["text"])]
    column_edges = cluster([word["x1"] for word in numeric_words], 8.0)
    label_only = not column_edges

    if label_only:
        numeric_left = numeric_right = numeric_center = None
    else:
        numeric_left = min(word["x0"] for word in numeric_words)
        numeric_right = max(word["x1"] for word in numeric_words)
        numeric_center = sum(column_edges) / len(column_edges)

    rows = []
    for index in range(len(boundaries) - 1):
        band_top = boundaries[index]
        band_bottom = boundaries[index + 1]
        band = [
            word
            for word in words
            if band_top <= (word["top"] + word["bottom"]) / 2 < band_bottom
        ]
        if not band:
            continue

        id_words = []
        en_words = []
        numeric_tokens = []

        for word in band:
            if label_only:
                if word["x1"] <= page.width * 0.45:
                    id_words.append(word)
                else:
                    en_words.append(word)
            elif is_number(word["text"]) or word["text"] in ("(", ")", "-"):
                numeric_tokens.append(word)
            elif word["x1"] <= numeric_left - 2:
                id_words.append(word)
            elif word["x0"] >= numeric_right + 5:
                en_words.append(word)
            elif (word["x0"] + word["x1"]) / 2 < numeric_center:
                id_words.append(word)
            else:
                en_words.append(word)

        label_id = " ".join(
            word["text"]
            for word in sorted(id_words, key=lambda item: (round(item["top"], 1), item["x0"]))
        ).strip()
        label_en = " ".join(
            word["text"]
            for word in sorted(en_words, key=lambda item: (round(item["top"], 1), item["x0"]))
        ).strip()

        values = [None] * len(column_edges)
        for cell in group_cells(numeric_tokens):
            raw = " ".join(word["text"] for word in cell).strip()
            if not raw:
                continue
            right = max(word["x1"] for word in cell)
            column = min(
                range(len(column_edges)),
                key=lambda item: abs(right - column_edges[item]),
            )
            if values[column] is None:
                values[column] = raw
            else:
                values[column] = f"{values[column]} {raw}"

        if not label_id and not label_en and not any(values):
            continue

        rows.append(
            {
                "page": page.page_number,
                "label_id": label_id,
                "label_en": label_en,
                "values": values,
                "x0": min((word["x0"] for word in band), default=None),
            }
        )

    return merge_continuation_rows(rows)


def merge_continuation_rows(rows: list[dict]) -> list[dict]:
    """Menggabungkan baris lanjutan tanpa nilai ke baris sebelumnya."""
    merged = []
    for row in rows:
        if (
            merged
            and not any(row["values"])
            and row["label_id"]
            and row["label_id"][0].islower()
        ):
            merged[-1]["label_id"] = f"{merged[-1]['label_id']} {row['label_id']}".strip()
            merged[-1]["label_en"] = f"{merged[-1]['label_en']} {row['label_en']}".strip()
        else:
            merged.append(row)
    return merged


def classify_row(row: dict) -> str:
    """Menentukan jenis baris: total, section_header, atau line_item."""
    has_values = any(value is not None for value in row["values"])
    label = f"{row['label_id']} {row['label_en']}".lower()
    if re.search(r"\b(jumlah|total)\b", label):
        return "total"
    if not has_values and (row["x0"] is None or row["x0"] <= 70):
        return "section_header"
    return "line_item"


def columns_for_scope(scope: str, header_dates: list[str], metadata: dict) -> list[dict]:
    """Menentukan dua kolom nilai dan role current/prior untuk satu scope."""
    if len(header_dates) >= 2:
        keys = header_dates[:2]
    else:
        keys = [
            metadata["period"],
            metadata["period_prior_year"]
            if scope == "neraca"
            else metadata["period_prior"],
        ]
    return [
        {"key": key, "role": "current" if index == 0 else "prior"}
        for index, key in enumerate(keys)
    ]


def build_rows(raw_rows: list[dict], doc_id: str, scope: str, columns: list[dict]) -> list[dict]:
    """Mengubah baris internal menjadi struktur JSON final yang siap dikonsumsi RAG."""
    rows = []
    for index, row in enumerate(raw_rows, 1):
        values = {}
        for value_index, column in enumerate(columns):
            raw = (
                row["values"][value_index]
                if value_index < len(row["values"])
                else None
            )
            values[column["key"]] = (
                {"raw": raw, "value": normalize_number(raw)}
                if raw is not None
                else None
            )

        rows.append(
            {
                "row_id": f"{doc_id}-{scope}-p{row['page']}-r{index:03d}",
                "page": row["page"],
                "row_type": classify_row(row),
                "label_id": row["label_id"],
                "label_en": row["label_en"],
                "values": values,
            }
        )
    return rows


def extract_document(path: Path) -> dict:
    """Mengekstrak satu PDF menjadi metadata dan tiga scope laporan keuangan."""
    with pdfplumber.open(path) as pdf:
        first_page_text = pdf.pages[0].extract_text() or ""
        second_page_text = pdf.pages[1].extract_text() or ""
        metadata = document_metadata(path, first_page_text, second_page_text)
        metadata["page_count"] = len(pdf.pages)

        scopes = {
            name: {
                **titles,
                "statement_codes": [],
                "columns": [],
                "pages": [],
                "rows": [],
            }
            for name, titles in SCOPE_TITLES.items()
        }
        raw_rows = {name: [] for name in SCOPE_TITLES}
        header_dates = {name: [] for name in SCOPE_TITLES}

        current_scope = None
        current_code = None

        for page_number, page in enumerate(pdf.pages, 1):
            text = page.extract_text() or ""
            code_match = CODE_RE.match(text)

            if code_match:
                current_code = code_match.group(1)
                current_scope = scope_for_code(current_code)
                if current_scope is not None:
                    header_dates[current_scope] = extract_header_dates(text[:300])

            if current_scope is None:
                continue

            page_rows = parse_page_rows(page, bool(code_match))
            if not page_rows:
                continue

            scope = scopes[current_scope]
            if current_code not in scope["statement_codes"]:
                scope["statement_codes"].append(current_code)
            scope["pages"].append(page_number)
            raw_rows[current_scope].extend(page_rows)

        for name, scope in scopes.items():
            columns = columns_for_scope(name, header_dates[name], metadata)
            scope["columns"] = columns
            scope["rows"] = build_rows(
                merge_continuation_rows(raw_rows[name]),
                metadata["doc_id"],
                name,
                columns,
            )

    metadata["scopes"] = scopes
    return metadata


class PdfStatementSource:
    """StatementSource berbasis PDF di direktori dokumen."""

    def __init__(self, docs_dir: Path | str | None = None):
        self.docs_dir = Path(docs_dir) if docs_dir is not None else settings.DOCS_DIR

    def documents(self) -> list[dict]:
        """Mengekstrak seluruh PDF yang tersedia."""
        return [extract_document(path) for path in sorted(self.docs_dir.glob("*.pdf"))]
