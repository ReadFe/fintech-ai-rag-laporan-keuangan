"""Use case pencarian laporan keuangan."""

from domain.filtering import infer_filters
from domain.ports import ChunkStore as ChunkStorePort
from domain.qa_policy import validate_request
from domain.ranking import (
    CANDIDATE_MULTIPLIER,
    MAX_RESULTS,
    NUMBER_FUSION_BOOST,
    fuse,
)
from domain.text import canonical_values, extract_numbers, tokenize
from repositories.store import ChunkStore


def search(
    query: str,
    mode: str = "semantic",
    filters: dict | None = None,
    n_results: int = 5,
    store: ChunkStorePort | None = None,
) -> list[dict]:
    """Menjalankan pencarian semantic, keyword, atau hybrid."""
    query = validate_request(query, mode)
    n_results = max(1, min(int(n_results or 5), MAX_RESULTS))
    candidate_n = min(MAX_RESULTS, max(n_results * CANDIDATE_MULTIPLIER, 20))

    store = store or ChunkStore()
    chunks = store.all_chunks()
    chunk_by_id = {chunk["id"]: chunk for chunk in chunks}
    effective_filters = infer_filters(query, filters, store.known_tickers())

    dense_ids: list[str] = []
    dense_by_id: dict[str, dict] = {}
    dense_distances: dict[str, float] = {}
    if mode in ("semantic", "hybrid"):
        for row in store.semantic(query, effective_filters, candidate_n):
            dense_ids.append(row["id"])
            dense_by_id[row["id"]] = {
                "metadata": row["metadata"],
                "document": row["document"],
            }
            dense_distances[row["id"]] = row["distance"]

    query_numbers = extract_numbers(query)
    number_targets = set(query_numbers)
    matched_counts = {
        chunk["id"]: len(number_targets & canonical_values(chunk["metadata"]))
        for chunk in chunks
    }

    keyword_ids: list[str] = []
    keyword_scores: dict[str, float] = {}
    if mode in ("keyword", "hybrid"):
        query_tokens = tokenize(query) + query_numbers
        for row in store.keyword(query_tokens, effective_filters, candidate_n):
            keyword_ids.append(row["id"])
            keyword_scores[row["id"]] = row["score"]

    if mode == "semantic":
        ordered, fusion, dense_ranks, keyword_ranks = fuse(dense_ids, [])
    elif mode == "keyword":
        ordered, fusion, dense_ranks, keyword_ranks = fuse([], keyword_ids)
    else:
        ordered, fusion, dense_ranks, keyword_ranks = fuse(dense_ids, keyword_ids)

    for chunk_id in ordered:
        fusion[chunk_id] += NUMBER_FUSION_BOOST * matched_counts.get(chunk_id, 0)
    ordered.sort(key=lambda chunk_id: (-fusion[chunk_id], chunk_id))

    rows = []
    for chunk_id in ordered[:n_results]:
        chunk = chunk_by_id.get(chunk_id, {})
        dense = dense_by_id.get(chunk_id, {})
        distance = dense_distances.get(chunk_id)
        rows.append(
            {
                "id": chunk_id,
                "document": chunk.get("text") or dense.get("document") or "",
                "metadata": chunk.get("metadata") or dense.get("metadata") or {},
                "distance": float(distance) if distance is not None else None,
                "score": round(fusion.get(chunk_id, 0.0), 8),
                "exact_number_matches": matched_counts.get(chunk_id, 0),
                "semantic_rank": dense_ranks.get(chunk_id),
                "keyword_rank": keyword_ranks.get(chunk_id),
                "keyword_score": round(keyword_scores[chunk_id], 6)
                if chunk_id in keyword_scores
                else None,
            }
        )
    return rows
