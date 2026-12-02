"""Antarmuka terminal untuk bertanya pada model lokal dengan konteks data ChromaDB."""

import argparse
import os

from services.qa import answer
from domain.qa_policy import MODES
from settings import DEFAULT_MODEL, DEFAULT_N_RESULTS

EXIT_WORDS = {"keluar", "exit", "quit", ":q"}


def print_sources(rows: list[dict]) -> None:
    """Menampilkan baris tabel dari database yang dipakai sebagai konteks."""
    print("BARIS TABEL DARI DATABASE:")
    for index, row in enumerate(rows, 1):
        meta = row["metadata"]
        print(
            f"  [{index}] {row['id']} | {meta.get('emiten', '-')} | "
            f"{meta.get('tipe', '-')} | {meta.get('label_id', '-')} | "
            f"current={meta.get('nilai_current', '-')} | "
            f"prior={meta.get('nilai_prior', '-')} | {meta.get('unit', '-')}"
        )


def main() -> None:
    """Menjalankan satu pertanyaan atau loop tanya-jawab interaktif di terminal."""
    parser = argparse.ArgumentParser(description="Tanya model lokal berdasarkan data ChromaDB.")
    parser.add_argument("query", nargs="?", help="pertanyaan; kosongkan untuk mode interaktif")
    parser.add_argument("--model", default=os.environ.get("OLLAMA_MODEL", DEFAULT_MODEL))
    parser.add_argument("--mode", choices=MODES, default="hybrid")
    parser.add_argument("--n-results", type=int, default=DEFAULT_N_RESULTS)
    args = parser.parse_args()

    if args.query:
        try:
            reply, rows = answer(args.query, args.model, args.mode, args.n_results)
        except (RuntimeError, ValueError) as exc:
            parser.exit(1, f"Error: {exc}\n")
        print_sources(rows)
        print(f"JAWABAN ({args.model}): {reply}")
        return

    print(f"Model: {args.model} | mode: {args.mode} | ketik 'keluar' untuk berhenti.")
    while True:
        try:
            query = input("Pertanyaan> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not query or query.lower() in EXIT_WORDS:
            break
        try:
            reply, rows = answer(query, args.model, args.mode, args.n_results)
        except (RuntimeError, ValueError) as exc:
            print(f"Error: {exc}")
            continue
        print_sources(rows)
        print(f"JAWABAN ({args.model}): {reply}\n")
