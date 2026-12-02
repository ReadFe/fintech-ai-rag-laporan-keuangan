import pytest

from services.qa import answer
from domain.qa_policy import validate_request


class FakeStore:
    def __init__(self):
        self.metadata = {
            "emiten": "BBCA",
            "tipe": "neraca",
            "nilai_current": 45_215_827,
            "unit": "juta IDR",
            "currency": "IDR",
        }

    def all_chunks(self):
        return [{"id": "baris-1", "text": "kas", "metadata": self.metadata}]

    def known_tickers(self):
        return ["BBCA"]

    def semantic(self, query, filters, n_results):
        return [
            {
                "id": "baris-1",
                "metadata": self.metadata,
                "document": "kas",
                "distance": 0.1,
            }
        ]

    def keyword(self, tokens, filters, n_results):
        return []


class FakeLlm:
    def __init__(self):
        self.captured = {}

    def answer(self, query, context, model):
        self.captured = {"query": query, "context": context, "model": model}
        return "Jawaban auditor"


def test_answer_masuk_lewat_services_dan_port():
    store = FakeStore()
    llm = FakeLlm()

    reply, rows = answer(
        "kas BBCA", model="model-uji", mode="semantic", store=store, client=llm
    )

    assert reply == "Jawaban auditor"
    assert rows[0]["id"] == "baris-1"
    assert llm.captured["query"] == "kas BBCA"
    assert llm.captured["model"] == "model-uji"
    assert "id=baris-1" in llm.captured["context"]
    assert "45.215.827 juta IDR" in llm.captured["context"]


def test_validasi_pertanyaan_terpusat():
    assert validate_request("  kas BBCA  ", "hybrid") == "kas BBCA"
    with pytest.raises(ValueError, match="query kosong"):
        validate_request("   ", "hybrid")
    with pytest.raises(ValueError, match="mode tidak dikenal"):
        validate_request("kas BBCA", "unknown")
