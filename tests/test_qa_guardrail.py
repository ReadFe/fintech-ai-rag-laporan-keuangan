import json

from domain import qa_policy
from services.qa import answer


METADATA = {
    "emiten": "BBCA",
    "label_id": "Laba bersih",
    "label_en": "Net profit",
    "periode_label": "Q3-2026",
    "unit": "juta IDR",
    "currency": "IDR",
    "kolom_current": "2026-09-30",
    "kolom_prior": "2025-09-30",
    "nilai_current": 45_215_827,
    "raw_current": "45.215.827",
    "nilai_prior": 40_000_000,
    "raw_prior": "40.000.000",
}


class FakeStore:
    def __init__(self):
        self.rows = [
            {"id": "bbca-pnl", "metadata": METADATA, "document": "kas"},
            {
                "id": "bbri-pnl",
                "metadata": {
                    **METADATA,
                    "emiten": "BBRI",
                    "nilai_current": 30_000_000,
                    "raw_current": "30.000.000",
                    "nilai_prior": 28_000_000,
                    "raw_prior": "28.000.000",
                },
                "document": "kas",
            },
        ]

    def all_chunks(self):
        return self.rows

    def known_tickers(self):
        return ["BBCA", "BBRI"]

    def semantic(self, query, filters, n_results):
        return [
            {
                "id": row["id"],
                "metadata": row["metadata"],
                "document": row["document"],
                "distance": 0.1,
            }
            for row in self.rows
        ]

    def keyword(self, tokens, filters, n_results):
        return []


class FakePromptClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.messages = []

    def generate(self, messages, model):
        self.messages.append(messages)
        return self.responses.pop(0)


def extraction_response():
    return json.dumps(
        {
            "operation": "difference",
            "operands": [
                {"id": "bbca-pnl", "field": "current", "raw": "45.215.827"},
                {"id": "bbri-pnl", "field": "current", "raw": "30.000.000"},
            ],
        }
    )


def test_route_komparatif_memisahkan_ekstraksi_hitung_dan_narasi():
    client = FakePromptClient([extraction_response(), "Narasi auditor final."])

    reply, rows = answer(
        "Berapa selisih laba bersih BBCA dan BBRI?",
        mode="semantic",
        store=FakeStore(),
        prompt_client=client,
    )

    assert reply == "Narasi auditor final."
    assert [row["id"] for row in rows] == ["bbca-pnl", "bbri-pnl"]
    assert len(client.messages) == 2
    extraction_user = client.messages[0][-1]["content"]
    assert "15.215.827" not in extraction_user
    assert "Dilarang menghitung" in client.messages[0][0]["content"]
    narration_user = client.messages[1][-1]["content"]
    assert "15.215.827 juta IDR" in narration_user
    assert "operand pertama lebih besar" in narration_user


def test_ekstraksi_gagal_tanpa_memanggil_narasi():
    client = FakePromptClient(["bukan json"])

    reply, rows = answer(
        "Berapa selisih laba bersih BBCA dan BBRI?",
        mode="semantic",
        store=FakeStore(),
        prompt_client=client,
    )

    assert reply == qa_policy.NO_DATA_ANSWER
    assert rows
    assert len(client.messages) == 1


def test_prompt_ekstraksi_meminta_raw_dan_menolak_perhitungan():
    messages = qa_policy.extraction_messages("selisih", "id=bbca-pnl", "difference")

    assert messages[0]["role"] == "system"
    assert messages[1]["role"] == "user"
    assert "OPERASI WAJIB: difference" in messages[1]["content"]
    assert '"raw"' in messages[0]["content"]
    assert "Dilarang menghitung" in messages[0]["content"]
