"""Kontrak domain untuk adapter infrastruktur."""

from typing import Protocol, runtime_checkable


@runtime_checkable
class StatementSource(Protocol):
    """Sumber dokumen laporan keuangan yang sudah terstruktur."""

    def documents(self) -> list[dict]:
        """Mengembalikan seluruh dokumen hasil ekstraksi."""
        ...


@runtime_checkable
class ChunkStore(Protocol):
    """Penyimpanan chunk sekaligus indeks pencarian dan inspeksi."""

    def save(self, chunks: list[dict]) -> None:
        """Menyimpan chunk dan memperbarui semua indeks secara idempoten."""
        ...

    def all_chunks(self) -> list[dict]:
        """Mengembalikan seluruh chunk yang tersimpan."""
        ...

    def known_tickers(self) -> list[str]:
        """Mengembalikan daftar emiten yang tersedia."""
        ...

    def semantic(
        self, query: str, filters: dict | None, n_results: int
    ) -> list[dict]:
        """Mencari chunk berdasarkan kemiripan vektor."""
        ...

    def keyword(
        self, tokens: list[str], filters: dict | None, n_results: int
    ) -> list[dict]:
        """Mencari chunk berdasarkan indeks BM25."""
        ...

    def smoke(self) -> list[tuple[str, float]]:
        """Menjalankan satu query contoh untuk memeriksa filter metadata."""
        ...


@runtime_checkable
class LlmClient(Protocol):
    """Klien model bahasa yang menerima konteks auditor."""

    def answer(self, query: str, context: str, model: str) -> str:
        """Menghasilkan jawaban dari pertanyaan dan konteks yang diberikan."""
        ...


@runtime_checkable
class PromptClient(Protocol):
    """Klien model bahasa yang menerima pesan sistem dan pengguna mentah."""

    def generate(self, messages: list[dict], model: str) -> str:
        """Menghasilkan teks dari daftar pesan yang diberikan."""
        ...
