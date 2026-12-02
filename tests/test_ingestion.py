import json

import settings
from services.ingestion import ingest_pdf, run


class FakeSource:
    def documents(self):
        return [
            {
                "ticker": "BBCA",
                "entity": "Bank Central Asia",
                "doc_id": "bbca-2026",
                "period": "2026-09-30",
                "currency": "IDR",
                "unit": "juta IDR",
                "scale": 1_000_000,
                "scopes": {
                    "neraca": {
                        "title_id": "Neraca",
                        "title_en": "Statement of Financial Position",
                        "columns": [{"key": "2026-09-30", "role": "current"}],
                        "rows": [
                            {
                                "row_id": "baris-1",
                                "page": 2,
                                "row_type": "line_item",
                                "label_id": "Kas",
                                "label_en": "Cash",
                                "values": {
                                    "2026-09-30": {
                                        "raw": "45.215.827",
                                        "value": 45_215_827,
                                    }
                                },
                            }
                        ],
                    }
                },
            }
        ]


class FakeStore:
    def __init__(self):
        self.saved = None

    def save(self, chunks):
        self.saved = chunks

    def smoke(self):
        return []


def test_ingestion_menyimpan_dokumen_dan_chunk_lewat_port(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(settings, "OUTPUT_FILE", tmp_path / "financial_statements.json")
    store = FakeStore()

    run(source=FakeSource(), store=store)

    written = json.loads(settings.OUTPUT_FILE.read_text(encoding="utf-8"))
    assert written["documents"][0]["ticker"] == "BBCA"
    assert store.saved[0]["id"] == "baris-1"
    assert store.saved[0]["metadata"]["emiten"] == "BBCA"


class MergeStore:
    def __init__(self, chunks):
        self.chunks = chunks
        self.saved = None

    def all_chunks(self):
        return list(self.chunks)

    def save(self, chunks):
        self.saved = chunks


def test_ingest_pdf_menambah_chunk_tanpa_menghapus_yang_lama(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "OUTPUT_DIR", tmp_path)
    output_file = tmp_path / "financial_statements.json"
    monkeypatch.setattr(settings, "OUTPUT_FILE", output_file)
    output_file.write_text(
        json.dumps({"documents": [{"doc_id": "lama"}]}), encoding="utf-8"
    )
    monkeypatch.setattr(
        "services.ingestion.extract_document", lambda path: FakeSource().documents()[0]
    )
    store = MergeStore(
        [
            {
                "id": "baris-lama",
                "text": "lama",
                "search_text": "lama",
                "metadata": {"emiten": "BBRI"},
            }
        ]
    )

    result = ingest_pdf(tmp_path / "dummy.pdf", store=store)

    ids = [chunk["id"] for chunk in store.saved]
    assert "baris-lama" in ids
    assert "baris-1" in ids
    assert result["total_chunks"] == 2
    documents = json.loads(output_file.read_text(encoding="utf-8"))["documents"]
    assert {document["doc_id"] for document in documents} == {"lama", "bbca-2026"}
