"""Konfigurasi lintas layer: path, collection, dan layanan eksternal."""

from pathlib import Path

DOCS_DIR = Path("docs")
OUTPUT_DIR = Path("output")
OUTPUT_FILE = OUTPUT_DIR / "financial_statements.json"
CHUNKS_FILE = OUTPUT_DIR / "financial_chunks.json"
CHROMA_DIR = Path("chroma_db")
COLLECTION_NAME = "laporan_keuangan"
BATCH_SIZE = 100

OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
DEFAULT_MODEL = "llama3.1:8b"
DEFAULT_N_RESULTS = 8
TIMEOUT_SECONDS = 300
