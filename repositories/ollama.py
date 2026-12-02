"""Adapter LLM: klien HTTP Ollama dan chat model LangChain."""

import json
import urllib.error
import urllib.request

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult

import settings
from domain.qa_policy import PROMPT

ROLE_MAP = {"system": "system", "human": "user", "ai": "assistant"}


def ask_model(messages: list[dict], model: str) -> str:
    """Mengirim pesan ke Ollama dan mengembalikan teks jawaban model."""
    payload = json.dumps(
        {
            "model": model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": 0},
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        settings.OLLAMA_URL,
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(
            request, timeout=settings.TIMEOUT_SECONDS
        ) as response:
            body = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Ollama HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(
            f"Ollama tidak dapat dijangkau di {settings.OLLAMA_URL}: {exc.reason}"
        ) from exc
    return str(body.get("message", {}).get("content", "")).strip()


class OllamaChat(BaseChatModel):
    """Chat model LangChain untuk endpoint chat Ollama lokal."""

    model: str = settings.DEFAULT_MODEL

    @property
    def _llm_type(self) -> str:
        return "ollama-chat"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs,
    ) -> ChatResult:
        payload = [
            {
                "role": ROLE_MAP.get(message.type, "user"),
                "content": str(message.content),
            }
            for message in messages
        ]
        return ChatResult(
            generations=[
                ChatGeneration(message=AIMessage(content=ask_model(payload, self.model)))
            ]
        )


class OllamaClient:
    """LlmClient berbasis Ollama lokal."""

    def generate(self, messages: list[dict], model: str) -> str:
        """Mengirim payload pesan mentah ke model."""
        return ask_model(messages, model)

    def answer(self, query: str, context: str, model: str) -> str:
        """Menjalankan chain prompt auditor hingga jawaban akhir."""
        chain = PROMPT | OllamaChat(model=model)
        return str(
            chain.invoke(
                {"query": query, "context": context or "(tidak ada baris)"}
            ).content
        )
