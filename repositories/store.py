"""Adapter penyimpanan: JSON, ChromaDB, dan BM25 dalam satu ChunkStore."""

import json
from pathlib import Path

import chromadb
from chromadb.utils.embedding_functions import DefaultEmbeddingFunction
from rank_bm25 import BM25Okapi

import settings
from domain.filtering import FILTER_KEYS, as_values, matches_filters
from domain.text import build_search_text, tokenize


def build_where(filters: dict | None) -> dict | None:
    """Menyusun filter metadata Chroma dari filter aplikasi."""
    clauses = []
    for key in FILTER_KEYS:
        values = as_values((filters or {}).get(key))
        if not values:
            continue
        if len(values) == 1:
            clauses.append({key: values[0]})
        else:
            clauses.append({"$or": [{key: value} for value in values]})
    if not clauses:
        return None
    return clauses[0] if len(clauses) == 1 else {"$and": clauses}


class ChunkStore:
    """Menyimpan chunk sekaligus menyediakan tiga mode inspeksi dan pencarian."""

    def __init__(
        self,
        chunks_file: Path | str | None = None,
        chroma_dir: Path | str | None = None,
        collection_name: str | None = None,
        batch_size: int | None = None,
    ):
        self.chunks_file = Path(chunks_file) if chunks_file is not None else settings.CHUNKS_FILE
        self.chroma_dir = Path(chroma_dir) if chroma_dir is not None else settings.CHROMA_DIR
        self.collection_name = collection_name or settings.COLLECTION_NAME
        self.batch_size = batch_size or settings.BATCH_SIZE
        self._chunks_key = None
        self._chunks: list[dict] = []
        self._bm25: BM25Okapi | None = None
        self._collection = None

    def _fingerprint(self) -> tuple[str, int]:
        return (str(self.chunks_file), self.chunks_file.stat().st_mtime_ns)

    def _load_chunks(self) -> list[dict]:
        key = self._fingerprint()
        if self._chunks_key != key:
            with self.chunks_file.open(encoding="utf-8") as file:
                self._chunks = json.load(file)["chunks"]
            self._chunks_key = key
            self._bm25 = None
        return self._chunks

    def _get_collection(self):
        if self._collection is None:
            client = chromadb.PersistentClient(path=str(self.chroma_dir))
            self._collection = client.get_or_create_collection(
                name=self.collection_name,
                metadata={"hnsw:space": "cosine"},
                embedding_function=DefaultEmbeddingFunction(),
            )
        return self._collection

    def _get_bm25(self) -> BM25Okapi:
        if self._bm25 is None:
            corpus = [
                tokenize(chunk.get("search_text") or build_search_text(chunk["metadata"]))
                for chunk in self._load_chunks()
            ]
            self._bm25 = BM25Okapi(corpus)
        return self._bm25

    def save(self, chunks: list[dict]) -> None:
        """Menulis JSON lalu meng-upsert ke Chroma dan membatalkan cache indeks."""
        self.chunks_file.parent.mkdir(exist_ok=True)
        with self.chunks_file.open("w", encoding="utf-8") as file:
            json.dump({"chunks": chunks}, file, ensure_ascii=False, indent=2)

        collection = self._get_collection()
        for start in range(0, len(chunks), self.batch_size):
            batch = chunks[start : start + self.batch_size]
            collection.upsert(
                ids=[chunk["id"] for chunk in batch],
                documents=[chunk["text"] for chunk in batch],
                metadatas=[chunk["metadata"] for chunk in batch],
            )
        print(f"Chroma collection '{self.collection_name}': {collection.count()} chunk")
        self._chunks_key = None
        self._bm25 = None

    def all_chunks(self) -> list[dict]:
        """Mengembalikan seluruh chunk dari JSON."""
        return list(self._load_chunks())

    def known_tickers(self) -> list[str]:
        """Mengembalikan daftar emiten unik dari chunk."""
        return sorted(
            {
                metadata
                for chunk in self._load_chunks()
                if (metadata := chunk["metadata"].get("emiten"))
            }
        )

    def semantic(
        self, query: str, filters: dict | None, n_results: int
    ) -> list[dict]:
        """Mencari chunk dengan query vektor Chroma."""
        result = self._get_collection().query(
            query_texts=[query],
            n_results=n_results,
            where=build_where(filters),
            include=["metadatas", "documents", "distances"],
        )
        return [
            {
                "id": chunk_id,
                "metadata": result["metadatas"][0][index],
                "document": result["documents"][0][index],
                "distance": result["distances"][0][index],
            }
            for index, chunk_id in enumerate(result["ids"][0])
        ]

    def keyword(
        self, tokens: list[str], filters: dict | None, n_results: int
    ) -> list[dict]:
        """Mencari chunk dengan BM25 yang sudah difilter metadata."""
        scores = self._get_bm25().get_scores(tokens)
        candidates = []
        chunks = self._load_chunks()
        for index, chunk in enumerate(chunks):
            if not matches_filters(chunk["metadata"], filters):
                continue
            candidates.append((index, chunk, float(scores[index])))
        candidates.sort(key=lambda item: (-item[2], item[1]["id"]))
        return [
            {
                "id": chunk["id"],
                "metadata": chunk["metadata"],
                "document": chunk.get("text", ""),
                "score": score,
            }
            for _, chunk, score in candidates[:n_results]
        ]

    def smoke(self) -> list[tuple[str, float]]:
        """Menjalankan query contoh untuk memastikan filter metadata bekerja."""
        result = self._get_collection().query(
            query_texts=["Kas BBCA"],
            n_results=3,
            where={"$and": [{"emiten": "BBCA"}, {"tipe": "neraca"}]},
        )
        return [
            (metadata["label_id"], round(distance, 3))
            for metadata, distance in zip(
                result["metadatas"][0], result["distances"][0]
            )
        ]
