"""Use case tanya-jawab berbasis baris tabel hasil retrieval."""

from services.retrieval import search
from domain.calculation import CalculationError, compute, describe_result
from domain.extraction import ExtractionError, parse_extraction
from domain.ports import ChunkStore as ChunkStorePort, LlmClient, PromptClient
from domain.qa_policy import (
    NO_DATA_ANSWER,
    build_context,
    extraction_messages,
    narration_messages,
)
from domain.routing import route_operation
from repositories.ollama import OllamaClient
from settings import DEFAULT_MODEL, DEFAULT_N_RESULTS


def ask(query: str, context: str, model: str, client: LlmClient | None = None) -> str:
    """Menjalankan prompt auditor melalui LlmClient."""
    return (client or OllamaClient()).answer(query, context, model)


def _answer_comparative(
    query: str,
    rows: list[dict],
    context: str,
    operation: str,
    model: str,
    client: PromptClient,
) -> str:
    """Mengekstraksi angka, menghitung di backend, lalu meminta narasi hasilnya."""
    try:
        extraction = parse_extraction(
            client.generate(extraction_messages(query, context, operation), model),
            rows,
            operation,
        )
        result = compute(extraction.operation, extraction.operands)
    except (ExtractionError, CalculationError):
        return NO_DATA_ANSWER
    return client.generate(narration_messages(query, describe_result(result)), model)


def answer(
    query: str,
    model: str = DEFAULT_MODEL,
    mode: str = "hybrid",
    n_results: int = DEFAULT_N_RESULTS,
    *,
    store: ChunkStorePort | None = None,
    client: LlmClient | None = None,
    prompt_client: PromptClient | None = None,
) -> tuple[str, list[dict]]:
    """Menjawab pertanyaan dengan model lokal berdasarkan baris tabel retrieval."""
    rows = search(query, mode=mode, n_results=n_results, store=store)
    context = build_context(rows)
    operation = route_operation(query)
    if operation is None:
        return ask(query, context, model, client=client), rows

    generator = prompt_client
    if generator is None:
        generator = client if isinstance(client, PromptClient) else OllamaClient()
    return _answer_comparative(query, rows, context, operation, model, generator), rows
