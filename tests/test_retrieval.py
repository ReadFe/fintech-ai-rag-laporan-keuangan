import pytest

from services.retrieval import search
from domain.filtering import matches_filters
from domain.ranking import fuse
from repositories.store import build_where


def test_build_where_single_and_multiple_values():
    assert build_where({"emiten": "BBCA", "tipe": "laba_rugi"}) == {
        "$and": [{"emiten": "BBCA"}, {"tipe": "laba_rugi"}]
    }
    assert build_where({"emiten": ["BBCA", "BBRI"]}) == {
        "$or": [{"emiten": "BBCA"}, {"emiten": "BBRI"}]
    }


def test_matches_filters():
    metadata = {"emiten": "BBCA", "tipe": "laba_rugi"}
    assert matches_filters(metadata, {"emiten": ["BBCA", "BBRI"]})
    assert not matches_filters(metadata, {"tipe": "neraca"})


def test_fusion_is_deterministic():
    ordered, scores, dense_ranks, keyword_ranks = fuse(
        ["a", "b", "c"], ["c", "a"]
    )
    assert ordered == ["a", "c", "b"]
    assert scores["a"] > scores["c"] > scores["b"]
    assert dense_ranks == {"a": 1, "b": 2, "c": 3}
    assert keyword_ranks == {"c": 1, "a": 2}


def test_search_rejects_unknown_mode():
    with pytest.raises(ValueError):
        search("kas BBCA", mode="unknown")


class FakeStore:
    def __init__(self):
        self.metadata = {"emiten": "BBCA", "tipe": "neraca", "nilai_current": 100}
        self.chunk = {"id": "a", "text": "kas", "metadata": self.metadata}
        self.semantic_filters = None
        self.keyword_filters = None

    def all_chunks(self):
        return [self.chunk]

    def known_tickers(self):
        return ["BBCA"]

    def semantic(self, query, filters, n_results):
        self.semantic_filters = filters
        return [
            {
                "id": "a",
                "metadata": self.metadata,
                "document": "kas",
                "distance": 0.25,
            }
        ]

    def keyword(self, tokens, filters, n_results):
        self.keyword_filters = filters
        return [{"id": "a", "metadata": self.metadata, "document": "kas", "score": 1.0}]


def test_search_menggunakan_port_store_dan_menyimpulkan_emiten():
    store = FakeStore()
    results = search("kas BBCA 100", mode="hybrid", store=store)

    assert results[0]["id"] == "a"
    assert results[0]["distance"] == 0.25
    assert results[0]["exact_number_matches"] == 1
    assert store.semantic_filters == {"emiten": ["BBCA"]}
    assert store.keyword_filters == {"emiten": ["BBCA"]}


def test_hybrid_finds_specific_profit_number():
    results = search("laba BBCA 45.215.827", mode="hybrid", n_results=5)
    assert results
    top = results[0]
    assert top["metadata"]["emiten"] == "BBCA"
    assert top["metadata"]["tipe"] == "laba_rugi"
    assert top["metadata"]["nilai_current"] == 45215827
    assert top["keyword_rank"] is not None


def test_hybrid_respects_explicit_filter():
    results = search(
        "laba 45.215.827",
        mode="hybrid",
        filters={"emiten": "BBRI"},
        n_results=5,
    )
    assert results
    assert all(row["metadata"]["emiten"] == "BBRI" for row in results)


def test_semantic_mode_keeps_legacy_fields():
    results = search("Kas BBCA", mode="semantic", n_results=3)
    assert results
    assert {"id", "document", "metadata", "distance"} <= set(results[0])
