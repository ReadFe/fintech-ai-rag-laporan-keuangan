"""Use case pipeline ingestion PDF hingga siap dipakai retrieval."""

import json
from pathlib import Path

import settings
from domain.chunking import build_chunks, validate_chunks
from domain.ports import ChunkStore as ChunkStorePort, StatementSource
from repositories.pdf_source import PdfStatementSource, extract_document
from repositories.store import ChunkStore


def run(
    source: StatementSource | None = None, store: ChunkStorePort | None = None
) -> None:
    """Mengekstrak PDF, menyusun chunk, lalu menyimpannya ke store."""
    source = source or PdfStatementSource()
    store = store or ChunkStore()

    documents = source.documents()
    settings.OUTPUT_DIR.mkdir(exist_ok=True)
    with settings.OUTPUT_FILE.open("w", encoding="utf-8") as file:
        json.dump({"documents": documents}, file, ensure_ascii=False, indent=2)
    print(f"JSON disimpan di {settings.OUTPUT_FILE}")

    chunks = build_chunks(documents)
    validate_chunks(chunks)
    store.save(chunks)
    print(f"{len(chunks)} chunk disimpan di {settings.CHUNKS_FILE}")
    print("Contoh query:", store.smoke())


def _load_documents() -> list[dict]:
    """Membaca dokumen yang sudah ada, mengabaikan file yang belum ada/rusak."""
    try:
        with settings.OUTPUT_FILE.open(encoding="utf-8") as file:
            return json.load(file)["documents"]
    except (FileNotFoundError, KeyError, json.JSONDecodeError):
        return []


def ingest_pdf(path: Path | str, store: ChunkStorePort | None = None) -> dict:
    """Menambahkan satu PDF ke store tanpa menghapus chunk dokumen lain."""
    path = Path(path)
    store = store or ChunkStore()
    try:
        document = extract_document(path)
    except IndexError as exc:
        raise ValueError("PDF harus memiliki minimal 2 halaman") from exc

    chunks = build_chunks([document])
    validate_chunks(chunks)

    try:
        merged = list(store.all_chunks())
    except (FileNotFoundError, OSError):
        merged = []
    position = {chunk["id"]: index for index, chunk in enumerate(merged)}
    for chunk in chunks:
        if chunk["id"] in position:
            merged[position[chunk["id"]]] = chunk
        else:
            position[chunk["id"]] = len(merged)
            merged.append(chunk)
    store.save(merged)

    documents = [
        item for item in _load_documents() if item.get("doc_id") != document["doc_id"]
    ]
    documents.append(document)
    settings.OUTPUT_DIR.mkdir(exist_ok=True)
    with settings.OUTPUT_FILE.open("w", encoding="utf-8") as file:
        json.dump({"documents": documents}, file, ensure_ascii=False, indent=2)

    return {
        "doc_id": document["doc_id"],
        "ticker": document["ticker"],
        "period": document["period"],
        "chunks": len(chunks),
        "total_chunks": len(merged),
    }
