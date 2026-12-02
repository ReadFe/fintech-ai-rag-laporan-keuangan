import pytest
from langchain_core.messages import HumanMessage, SystemMessage

import repositories.ollama as ollama
from domain import qa_policy


def test_auditor_prompt_melarang_asumsi_dan_tebakan():
    prompt = qa_policy.AUDITOR_SYSTEM_PROMPT
    assert "auditor finansial" in prompt
    assert "Dilarang menebak" in prompt
    assert "di luar KONTEKS" in prompt
    assert "Data tidak ditemukan dalam konteks yang diberikan" in prompt
    assert "Jangan menolak menjawab" not in prompt


def test_prompt_template_memisahkan_system_dan_user():
    messages = qa_policy.PROMPT.format_messages(
        query="Berapa kas BBCA?", context="[1] id=bbca-neraca | kas=100"
    )
    assert messages[0].content == qa_policy.AUDITOR_SYSTEM_PROMPT
    assert isinstance(messages[0], SystemMessage)
    assert isinstance(messages[1], HumanMessage)
    assert "[1] id=bbca-neraca | kas=100" in messages[1].content
    assert "PERTANYAAN: Berapa kas BBCA?" in messages[1].content


def test_chain_mengirim_peran_system_dan_user_ke_ollama(monkeypatch):
    captured = {}

    def fake_ask_model(messages, model):
        captured["messages"] = messages
        captured["model"] = model
        return "Jawaban auditor"

    monkeypatch.setattr(ollama, "ask_model", fake_ask_model)
    reply = ollama.OllamaClient().answer("Berapa kas?", "kas=100", "model-uji")

    assert reply == "Jawaban auditor"
    assert captured["model"] == "model-uji"
    assert [message["role"] for message in captured["messages"]] == [
        "system",
        "user",
    ]


def test_ollama_chat_memetakan_peran_langchain(monkeypatch):
    captured = {}
    monkeypatch.setattr(
        ollama,
        "ask_model",
        lambda messages, model: captured.setdefault("messages", messages) or "ok",
    )
    chat = ollama.OllamaChat(model="model-uji")
    chat.invoke(
        [SystemMessage(content="aturan"), HumanMessage(content="pertanyaan")]
    )
    assert [message["role"] for message in captured["messages"]] == [
        "system",
        "user",
    ]


def test_ollama_client_memakai_placeholder_saat_konteks_kosong(monkeypatch):
    captured = {}
    monkeypatch.setattr(
        ollama,
        "ask_model",
        lambda messages, model: captured.setdefault("messages", messages) or "ok",
    )
    ollama.OllamaClient().answer("Berapa kas?", "", "model-uji")
    assert "(tidak ada baris)" in captured["messages"][-1]["content"]


def test_build_context_memakai_format_angka_indonesia():
    rows = [
        {
            "id": "bbca-neraca-p2-r001",
            "metadata": {
                "emiten": "BBCA",
                "tipe": "neraca",
                "nilai_current": 45_215_827,
                "raw_current": "45.215.827",
                "kolom_current": "2026-09-30",
                "unit": "juta IDR",
                "currency": "IDR",
            },
        }
    ]
    context = qa_policy.build_context(rows)
    assert "45.215.827 juta IDR" in context
    assert "[raw=45.215.827]" in context


@pytest.mark.parametrize("phrase", ["mengestimasi", "menghitung angka baru", "KONTEKS"])
def test_prompt_mencakup_larangan_lain(phrase):
    assert phrase in qa_policy.AUDITOR_SYSTEM_PROMPT
