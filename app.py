"""Antarmuka Streamlit untuk ingestion PDF dan tanya-jawab laporan keuangan."""

from datetime import date
from pathlib import Path

import streamlit as st

import settings
from domain.qa_policy import MODES
from repositories.store import ChunkStore
from services.ingestion import ingest_pdf
from services.qa import answer

QUARTERS = {1: "I", 2: "II", 3: "III", 4: "IV"}


@st.cache_resource
def get_store() -> ChunkStore:
    """Menyediakan satu ChunkStore untuk seluruh sesi Streamlit."""
    return ChunkStore()


def describe_store(store: ChunkStore) -> tuple[int, int, list[str]]:
    """Meringkas jumlah chunk, dokumen, dan emiten yang sudah terindeks."""
    try:
        chunks = store.all_chunks()
    except (FileNotFoundError, OSError):
        return 0, 0, []
    metadatas = [chunk["metadata"] for chunk in chunks]
    documents = {meta["doc_id"] for meta in metadatas if meta.get("doc_id")}
    tickers = sorted({meta["emiten"] for meta in metadatas if meta.get("emiten")})
    return len(chunks), len(documents), tickers


def render_sources(sources: list[dict]) -> None:
    """Menampilkan baris tabel yang dipakai sebagai konteks jawaban."""
    rows = [
        {
            "ID": str(row.get("id", "")),
            "Emiten": str(row.get("metadata", {}).get("emiten", "-")),
            "Tipe": str(row.get("metadata", {}).get("tipe", "-")),
            "Periode": str(row.get("metadata", {}).get("periode_label", "-")),
            "Label": str(row.get("metadata", {}).get("label_id", "-")),
            "Nilai": str(row.get("metadata", {}).get("nilai_current", "-")),
        }
        for row in sources
    ]
    st.dataframe(rows, hide_index=True, width="stretch")


def render_message(message: dict) -> None:
    """Merender satu pesan beserta sumbernya dari riwayat chat."""
    with st.chat_message(message["role"]):
        st.markdown(message["content"])
        sources = message.get("sources") or []
        if sources:
            with st.expander(f"Sumber ({len(sources)})"):
                render_sources(sources)


def main() -> None:
    """Menjalankan halaman unggah PDF dan chat interaktif."""
    st.set_page_config(page_title="RAG Laporan Keuangan", layout="wide")
    st.title("RAG Laporan Keuangan")
    st.caption("Unggah laporan keuangan, lalu tanyakan angka dan label di dalamnya.")

    if "messages" not in st.session_state:
        st.session_state.messages = []

    store = get_store()

    with st.sidebar:
        st.header("Pengaturan tanya-jawab")
        model = st.text_input("Model Ollama", value=settings.DEFAULT_MODEL)
        mode = st.selectbox("Mode pencarian", MODES, index=MODES.index("hybrid"))
        n_results = st.slider("Jumlah baris konteks", 1, 20, settings.DEFAULT_N_RESULTS)
        if st.button("Hapus riwayat chat", width="stretch"):
            st.session_state.messages = []
            st.rerun()

    col_upload, col_chat = st.columns([1, 2], gap="large")

    with col_upload:
        st.header("Unggah PDF")
        uploaded = st.file_uploader(
            "Pilih file PDF laporan keuangan",
            type="pdf",
            help="Format nama IDX seperti FinancialStatement-2026-III-BBCA.pdf "
            "akan otomatis dikenali sebagai emiten BBCA.",
        )
        ticker = st.text_input(
            "Kode emiten (opsional)",
            max_chars=5,
            help="Isi jika nama file bukan format IDX, misalnya BBCA.",
        )
        if st.button(
            "Indeks PDF",
            type="primary",
            width="stretch",
            disabled=uploaded is None,
        ):
            code = ticker.strip().upper()
            if code and (len(code) < 2 or not code.isalpha()):
                st.error("Kode emiten harus 2-5 huruf, misalnya BBCA.")
            else:
                docs_dir = Path(settings.DOCS_DIR)
                docs_dir.mkdir(exist_ok=True)
                if code:
                    quarter = QUARTERS[(date.today().month - 1) // 3 + 1]
                    filename = (
                        f"FinancialStatement-{date.today().year}-{quarter}-{code}.pdf"
                    )
                else:
                    filename = Path(uploaded.name).name
                target = docs_dir / filename
                with st.spinner("Membaca PDF dan menyusun chunk..."):
                    try:
                        target.write_bytes(uploaded.getbuffer())
                        result = ingest_pdf(target, store=store)
                    except Exception as exc:
                        st.error(f"Gagal mengindeks PDF: {exc}")
                    else:
                        st.success(
                            f"{result['chunks']} chunk dari {result['doc_id']} "
                            f"tersimpan. Total {result['total_chunks']} chunk."
                        )
                        if result["ticker"] is None:
                            st.info(
                                "Emiten tidak terdeteksi dari nama file. "
                                "Isi kode emiten lalu unggah ulang agar filter emiten bekerja."
                            )

        st.divider()
        st.subheader("Basis data")
        chunk_count, document_count, tickers = describe_store(store)
        st.metric("Chunk", chunk_count)
        st.metric("Dokumen", document_count)
        st.caption("Emiten: " + (", ".join(tickers) or "-"))

    with col_chat:
        st.header("Chat laporan keuangan")
        for message in st.session_state.messages:
            render_message(message)

        prompt = st.chat_input("Tanyakan misalnya: Berapa saldo kas BBCA?")
        if prompt:
            st.session_state.messages.append({"role": "user", "content": prompt})
            with st.chat_message("user"):
                st.markdown(prompt)
            with st.chat_message("assistant"):
                with st.spinner("Mencari data dan menjawab..."):
                    try:
                        reply, sources = answer(
                            prompt, model=model, mode=mode, n_results=n_results,
                            store=store,
                        )
                    except Exception as exc:
                        reply, sources = f"Gagal menjawab: {exc}", []
                st.markdown(reply)
                if sources:
                    with st.expander(f"Sumber ({len(sources)})"):
                        render_sources(sources)
            st.session_state.messages.append(
                {"role": "assistant", "content": reply, "sources": sources}
            )


if __name__ == "__main__":
    main()
