"""Aturan penyusunan dan validasi chunk laporan keuangan."""

from domain.text import build_search_text, format_amount


def quarter_label(iso: str | None) -> str | None:
    """Mengubah tanggal ISO menjadi label kuartal, misalnya Q3-2026."""
    if not iso:
        return None
    year, month, _ = iso.split("-")
    return f"Q{(int(month) - 1) // 3 + 1}-{year}"


def build_chunk_text(metadata: dict) -> str:
    """Menyusun teks yang akan di-embed dari metadata satu chunk."""
    label = f"{metadata.get('label_id', '')} / {metadata.get('label_en', '')}".strip(
        " /"
    )
    period = metadata.get("periode")
    period_label = metadata.get("periode_label")
    period_text = (
        f"{period_label} ({period})"
        if period_label and period
        else period_label or period
    )

    head_parts = [metadata.get("tipe_label"), metadata.get("emiten"), period_text]
    if metadata.get("seksi"):
        head_parts.append(
            f"seksi {metadata['seksi']} / {metadata.get('seksi_en', '')}".strip()
        )
    head = f"{label}. " + " ".join(str(part) for part in head_parts if part)

    value_parts = []
    for value_key, column_key, role in (
        ("nilai_current", "kolom_current", "current"),
        ("nilai_prior", "kolom_prior", "prior"),
    ):
        if value_key not in metadata:
            continue
        unit = metadata.get("unit", "")
        currency = metadata.get("currency", "")
        suffix = (
            unit
            if currency and currency in unit
            else " ".join(part for part in (unit, currency) if part)
        )
        amount = f"{format_amount(metadata[value_key])} {suffix}".strip()
        value_parts.append(f"{metadata.get(column_key)} ({role}): {amount}")

    parts = [head, "; ".join(value_parts), metadata.get("entity"), label]
    return " | ".join(str(part).strip() for part in parts if part)


def build_chunks(documents: list[dict]) -> list[dict]:
    """Membuat satu chunk per baris laporan dengan metadata siap Chroma."""
    chunks = []
    for document in documents:
        for scope_name, scope in document["scopes"].items():
            columns = scope["columns"]
            current_key = next(
                (column["key"] for column in columns if column["role"] == "current"),
                None,
            )
            prior_key = next(
                (column["key"] for column in columns if column["role"] == "prior"),
                None,
            )
            section_id = section_en = None

            for row in scope["rows"]:
                if row["row_type"] == "section_header":
                    section_id = row["label_id"]
                    section_en = row["label_en"]

                current = row["values"].get(current_key) if current_key else None
                prior = row["values"].get(prior_key) if prior_key else None
                metadata = {
                    "emiten": document["ticker"],
                    "entity": document["entity"],
                    "doc_id": document["doc_id"],
                    "periode": document["period"],
                    "periode_label": quarter_label(document["period"]),
                    "tipe": scope_name,
                    "tipe_label": scope["title_id"],
                    "row_id": row["row_id"],
                    "page": row["page"],
                    "row_type": row["row_type"],
                    "label_id": row["label_id"],
                    "label_en": row["label_en"],
                    "currency": document["currency"],
                    "unit": document["unit"],
                    "scale": document["scale"],
                    "kolom_current": current_key,
                    "kolom_prior": prior_key,
                    "seksi": section_id,
                    "seksi_en": section_en,
                }
                for value_key, raw_key, entry in (
                    ("nilai_current", "raw_current", current),
                    ("nilai_prior", "raw_prior", prior),
                ):
                    if entry and entry.get("value") is not None:
                        metadata[value_key] = entry["value"]
                    if entry and entry.get("raw") is not None:
                        metadata[raw_key] = entry["raw"]

                metadata = {
                    key: value for key, value in metadata.items() if value is not None
                }
                chunks.append(
                    {
                        "id": row["row_id"],
                        "text": build_chunk_text(metadata),
                        "search_text": build_search_text(metadata),
                        "metadata": metadata,
                    }
                )
    return chunks


def validate_chunks(chunks: list[dict]) -> None:
    """Memastikan id unik dan metadata hanya berisi tipe yang didukung Chroma."""
    ids = [chunk["id"] for chunk in chunks]
    if len(ids) != len(set(ids)):
        raise ValueError("chunk id tidak unik")
    for chunk in chunks:
        for key, value in chunk["metadata"].items():
            if not isinstance(value, (str, int, float, bool)):
                raise ValueError(
                    f"metadata {key} pada {chunk['id']} tidak didukung Chroma"
                )
