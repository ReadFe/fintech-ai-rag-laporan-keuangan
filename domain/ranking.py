"""Aturan penggabungan peringkat hasil pencarian."""

RRF_K = 60
SEMANTIC_WEIGHT = 1.0
KEYWORD_WEIGHT = 1.0
NUMBER_FUSION_BOOST = 0.05
CANDIDATE_MULTIPLIER = 4
MAX_RESULTS = 50


def rank_map(ids: list[str]) -> dict[str, int]:
    """Memetakan urutan hasil menjadi peringkat berbasis satu."""
    return {chunk_id: rank for rank, chunk_id in enumerate(ids, start=1)}


def fuse(
    dense_ids: list[str], keyword_ids: list[str]
) -> tuple[list[str], dict[str, float], dict[str, int], dict[str, int]]:
    """Menggabungkan dua urutan secara deterministik dengan reciprocal rank fusion."""
    dense_ranks = rank_map(dense_ids)
    keyword_ranks = rank_map(keyword_ids)
    ordered = list(dict.fromkeys(dense_ids + keyword_ids))
    fusion = {chunk_id: 0.0 for chunk_id in ordered}
    for chunk_id, rank in dense_ranks.items():
        fusion[chunk_id] += SEMANTIC_WEIGHT / (RRF_K + rank)
    for chunk_id, rank in keyword_ranks.items():
        fusion[chunk_id] += KEYWORD_WEIGHT / (RRF_K + rank)
    ordered.sort(key=lambda chunk_id: (-fusion[chunk_id], chunk_id))
    return ordered, fusion, dense_ranks, keyword_ranks
