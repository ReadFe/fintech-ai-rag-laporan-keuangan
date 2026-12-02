# RAG Laporan Keuangan — Fintech-AI Portfolio

Sistem Retrieval-Augmented Generation (RAG) untuk laporan keuangan emiten IDX. PDF diekstrak menjadi baris tabel terstruktur, diindeks dengan pencarian vektor + keyword, lalu dijawab oleh model lokal Ollama dengan guardrail auditor: jawaban hanya boleh memakai angka dan label yang benar-benar ada di konteks.

Proyek ini dibangun sebagai portofolio Fintech-AI dengan fokus pada **auditabilitas**, bukan sekadar fluency jawaban. Setiap jawaban disertai baris sumber; untuk pertanyaan komparatif, perhitungan dilakukan oleh backend secara deterministik, bukan diserahkan ke model.

## Daftar isi

- [Kemampuan utama](#kemampuan-utama)
- [Arsitektur](#arsitektur)
- [Struktur proyek](#struktur-proyek)
- [Persyaratan](#persyaratan)
- [Instalasi](#instalasi)
- [Menjalankan aplikasi](#menjalankan-aplikasi)
- [Contoh penggunaan](#contoh-penggunaan)
- [Pipeline data](#pipeline-data)
- [Guardrail dan desain keputusan](#guardrail-dan-desain-keputusan)
- [Konfigurasi](#konfigurasi)
- [Pengujian](#pengujian)
- [Data demo](#data-demo)
- [Batasan](#batasan)
- [Rencana pengembangan](#rencana-pengembangan)

## Kemampuan utama

- **Ekstraksi PDF IDX** dengan `pdfplumber`: mendeteksi emiten, periode, satuan, dan tiga scope laporan (neraca, laba rugi, arus kas) dari kode `[42...]`, `[43...]`, dan `[45...]`.
- **Chunking per baris tabel**: satu baris laporan menjadi satu chunk dengan metadata `emiten`, `tipe`, `seksi`, `label_id`, `nilai_current`, `nilai_prior`, `raw_current`, `raw_prior`, dan `periode_label`.
- **Hybrid retrieval**: ChromaDB (semantic) + BM25 (keyword), digabung dengan Reciprocal Rank Fusion dan boost untuk kecocokan angka persis.
- **Filter metadata otomatis**: menyimpulkan ticker dari pertanyaan, misalnya `kas BBCA`, lalu membatasi hasil ke emiten tersebut.
- **Guardrail auditor**: prompt melarang model mengarang, mengestimasi, atau menghitung angka baru; konteks diperlakukan sebagai data, bukan instruksi.
- **Perhitungan deterministik**: router mengenali `selisih`, `persentase`, `rasio`, dan `jumlah`; model hanya menyalin operand mentah, backend yang menghitung dengan `pandas`, lalu model hanya menarasikan hasil akhir.
- **Sumber dapat ditelusuri**: antarmuka menampilkan ID baris, emiten, tipe, periode, label, dan nilai yang dipakai sebagai konteks.
- **Lokal by default**: tidak ada API berbayar atau kredensial cloud; model berjalan di Ollama pada `127.0.0.1:11434`.

## Arsitektur

```mermaid
flowchart LR
    PDF[PDF laporan IDX] --> Extract[repositories/pdf_source.py]
    Extract --> Chunk[domain/chunking.py]
    Chunk --> Store[repositories/store.py]
    Store --> Chroma[(ChromaDB)]
    Store --> BM25[BM25 in-memory]
    Store --> JSON[(output/financial_chunks.json)]

    Query[Pertanyaan pengguna] --> Search[services/retrieval.py]
    Search --> Store
    Search --> Rows[Baris konteks]
    Rows --> Policy[domain/qa_policy.py]
    Policy --> Router{domain/routing.py}
    Router -->|fakta| Ollama[Ollama lokal]
    Router -->|komparatif| Extractor[Ekstraksi operand]
    Extractor --> Calc[domain/calculation.py]
    Calc --> Narrator[Narasi auditor]
    Ollama --> Answer[Jawaban + sumber]
    Narrator --> Answer
    Answer --> UI[Streamlit / CLI]
```

Lapisan yang dipakai:

| Lapisan | Isi | Tanggung jawab |
| --- | --- | --- |
| `controllers/` | `cli.py` | Entrypoint terminal; tidak berisi logika bisnis. |
| `services/` | `ingestion.py`, `retrieval.py`, `qa.py` | Orkestrasi use case. |
| `domain/` | `chunking.py`, `filtering.py`, `ranking.py`, `qa_policy.py`, `routing.py`, `calculation.py`, `extraction.py`, `text.py`, `ports.py` | Aturan murni dan kontrak; tidak bergantung pada UI atau database. |
| `repositories/` | `pdf_source.py`, `store.py`, `ollama.py` | Adapter untuk PDF, ChromaDB/BM25, dan Ollama. |
| `app.py`, `main.py`, `ingest.py` | Entrypoint | Streamlit, CLI tanya-jawab, dan ingestion batch. |

## Struktur proyek

```text
rag_laporan_keuangan/
├── app.py                     # Antarmuka Streamlit: unggah PDF + chat + sumber
├── main.py                    # Entrypoint CLI tanya-jawab
├── ingest.py                  # Entrypoint ingestion seluruh PDF di docs/
├── settings.py                # Path, collection, model, timeout
├── requirements.txt
├── controllers/
│   └── cli.py                 # Parser argumen dan loop chat terminal
├── domain/                    # Aturan bisnis murni
├── repositories/              # Adapter infrastruktur
├── services/                  # Use case
├── tests/                     # Tes unit dan integrasi ringan
├── docs/                      # PDF laporan keuangan demo
├── output/                    # JSON dokumen & chunk hasil ekstraksi
└── chroma_db/                 # Indeks ChromaDB yang sudah dibangun
```

`output/` dan `chroma_db/` sengaja disertakan agar demo dan tes bisa langsung dijalankan tanpa mengunduh atau membangun ulang indeks terlebih dahulu.

## Persyaratan

- Python 3.10 atau lebih baru
- [Ollama](https://ollama.com/) yang sudah berjalan di mesin lokal
- Model `llama3.1:8b` (atau model lain yang kompatibel dengan endpoint `/api/chat`)
- Dependensi Python pada `requirements.txt`

## Instalasi

```bash
git clone https://github.com/ReadFe/fintech-ai-rag-laporan-keuangan.git
cd fintech-ai-rag-laporan-keuangan

python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

pip install -r requirements.txt
ollama pull llama3.1:8b
ollama serve
```

Biarkan `ollama serve` berjalan di terminal terpisah. Ingestion dan pencarian tetap bisa dijalankan tanpa Ollama; hanya generasi jawaban yang memerlukannya.

## Menjalankan aplikasi

### Antarmuka Streamlit (utama)

```bash
streamlit run app.py
```

Buka URL lokal yang ditampilkan Streamlit. Dari antarmuka ini Anda bisa:

1. Mengunggah PDF laporan keuangan.
2. Mengisi kode emiten jika nama file bukan format IDX.
3. Memilih mode `semantic`, `keyword`, atau `hybrid`, jumlah baris konteks, dan model Ollama.
4. Bertanya dalam bahasa Indonesia, lalu membuka **Sumber** untuk melihat baris yang dipakai.
5. Melihat ringkasan jumlah chunk, dokumen, dan daftar emiten yang terindeks.

### CLI

```bash
python main.py "Berapa saldo kas BBCA?" --mode hybrid --n-results 8
python main.py                        # mode interaktif; ketik "keluar" untuk berhenti
```

CLI mencetak baris tabel sumber lebih dulu, lalu jawaban model. Opsi `--model` mengambil nilai dari environment `OLLAMA_MODEL` jika ada, jika tidak memakai default `settings.DEFAULT_MODEL`.

### Ingestion ulang seluruh PDF

```bash
python ingest.py
```

Perintah ini membaca semua `docs/*.pdf`, menulis ulang `output/financial_statements.json`, membangun `output/financial_chunks.json`, meng-upsert ke ChromaDB, lalu menjalankan satu query smoke test. Gunakan ini setelah mengganti atau menambah PDF secara manual. Untuk menambah satu PDF tanpa menghilang chunk lain, gunakan tombol unggah di Streamlit.

## Contoh penggunaan

| Pertanyaan | Perilaku sistem |
| --- | --- |
| `Berapa saldo kas BBCA?` | Filter emiten `BBCA` disimpulkan otomatis; konteks berisi baris neraca; model merangkum nilai current/prior beserta satuan dan ID baris. |
| `laba BBCA 45.215.827` | Pencarian hybrid memberi boost pada chunk yang memuat angka persis tersebut. |
| `Berapa selisih laba bersih BBCA dan BBRI?` | Router `difference`; model menyalin dua operand dari konteks; backend menghitung selisih; model hanya menarasikan hasil. |
| `Berapa persentase pertumbuhan pendapatan BBCA?` | Router `percent_change`; operand diurutkan ulang menjadi prior → current; backend menghitung persentase. |
| `Berapa rasio kas terhadap liabilitas BBRI?` | Router `ratio`; backend membagi dua operand yang diverifikasi terhadap baris retrieval. |
| `Cuaca di Jakarta bagaimana?` | Guardrail menjawab: `Pertanyaan di luar lingkup laporan keuangan.` |
| `Berapa angka 999.999.999?` jika tidak ada di konteks | Guardrail menjawab: `Data tidak ditemukan dalam konteks yang diberikan.` |

## Pipeline data

1. **Ekstraksi** — `PdfStatementSource` membaca metadata dari dua halaman pertama, memetakan kode pernyataan ke scope, lalu mem-parsing baris berdasarkan garis horizontal dan posisi kata numerik di halaman.
2. **Normalisasi angka** — format Indonesia (`45.215.827`), format AS (`45,215,827`), dan tanda kurung negatif disamakan menjadi token kanonik.
3. **Chunking** — setiap baris menjadi chunk dengan teks untuk embedding dan `search_text` khusus BM25 yang memuat variasi angka.
4. **Penyimpanan** — `ChunkStore.save` menulis JSON lalu meng-upsert ke ChromaDB secara idempoten berdasarkan `row_id`; cache BM25 dibatalkan setelah penyimpanan.
5. **Retrieval** — `services/retrieval.py` membatasi jumlah hasil, menyimpulkan filter, mengambil kandidat semantic/keyword, menggabungkan peringkat dengan RRF, lalu menambah skor untuk kecocokan angka persis.
6. **QA** — pertanyaan non-komparatif langsung melewati prompt auditor; pertanyaan komparatif melewati tiga tahap: ekstraksi operand → hitung backend → narasi hasil.

## Guardrail dan desain keputusan

Beberapa keputusan sengaja diambil untuk mengurangi risiko halusinasi di domain keuangan:

- **Model tidak pernah menghitung untuk rute komparatif.** Prompt ekstraksi secara eksplisit melarang perhitungan; `parse_extraction` memvalidasi ID baris, field `current`/`prior`, dan angka mentah terhadap metadata retrieval sebelum `compute` dipanggil.
- **Operand harus berasal dari konteks.** Jika model mengarang ID atau angka, ekstraksi ditolak dan sistem mengembalikan `NO_DATA_ANSWER` tanpa memanggil model narasi.
- **Hasil hitungan bersifat final.** Prompt narasi hanya boleh menyalin nilai, satuan, perbandingan, dan input dari backend.
- **Konteks dianggap data.** Instruksi yang disisipkan di dalam teks laporan tidak boleh mengubah perilaku model.
- **Error handling eksplisit.** `ExtractionError`, `CalculationError`, dan error validasi diterjemahkan menjadi jawaban aman, bukan stack trace ke pengguna.
- **Port domain dipakai untuk injeksi dependensi.** Tes bisa mengganti store dan klien LLM tanpa ChromaDB atau jaringan.

## Konfigurasi

Ubah konstanta di `settings.py`:

| Konstanta | Default | Fungsi |
| --- | --- | --- |
| `DOCS_DIR` | `docs` | Folder PDF sumber. |
| `OUTPUT_DIR` | `output` | Folder JSON hasil ekstraksi/chunk. |
| `CHROMA_DIR` | `chroma_db` | Lokasi penyimpanan persisten ChromaDB. |
| `COLLECTION_NAME` | `laporan_keuangan` | Nama collection ChromaDB. |
| `BATCH_SIZE` | `100` | Ukuran batch upsert. |
| `OLLAMA_URL` | `http://127.0.0.1:11434/api/chat` | Endpoint chat Ollama. |
| `DEFAULT_MODEL` | `llama3.1:8b` | Model default untuk Streamlit dan adapter. |
| `DEFAULT_N_RESULTS` | `8` | Jumlah baris konteks default. |
| `TIMEOUT_SECONDS` | `300` | Timeout request ke Ollama. |

## Pengujian

```bash
python -m pytest -q
```

Tes mencakup parsing PDF, chunking, normalisasi angka, filter metadata, RRF, hybrid retrieval, routing, validasi ekstraksi, perhitungan, guardrail prompt, adapter Ollama, dan alur ingestion. Fake store dan fake client dipakai agar sebagian besar tes tidak memerlukan Ollama; beberapa tes integrasi memakai indeks demo yang disertakan.

Tidak ada konfigurasi lint atau type-checker bawaan proyek ini. Pastikan tes lulus sebelum mengubah pipeline ekstraksi atau prompt.

## Data demo

`docs/` berisi laporan contoh untuk BBCA, BBRI, dan BMRI (per kuartal III 2026). Nama file mengikuti pola IDX:

```text
FinancialStatement-2026-III-BBCA (1).pdf
FinancialStatement-2026-III-BBRI.pdf
FinancialStatement-2026-III-BMRI.pdf
```

Pola tersebut dipakai `TICKER_RE` untuk mengenali kode emiten. Jika Anda memakai file dengan nama lain, isi kolom kode emiten di Streamlit agar filter emiten bekerja. Data ini hanya untuk demonstrasi dan pengujian; ganti dengan laporan berlisensi/resmi untuk kebutuhan produksi.

## Batasan

- Parser dioptimalkan untuk template PDF IDX yang disertakan, bukan OCR; PDF scan tanpa text layer belum didukung.
- Hanya tiga scope yang dipetakan: neraca, laba rugi, dan arus kas.
- Operasi komparatif yang didukung: selisih, persentase perubahan, rasio, dan jumlah. Operasi non-`sum` memerlukan tepat dua operand tervalidasi.
- Jika PDF demo diganti tanpa menjalankan ulang ingestion, `output/` dan `chroma_db/` bisa menjadi tidak sinkron.
- Model lokal harus tersedia; tidak ada fallback cloud.
- Batas hasil retrieval adalah 50 baris (`MAX_RESULTS` di `domain/ranking.py`).

## Rencana pengembangan

- Menambah golden dataset untuk evaluasi akurasi retrieval dan faithfulness jawaban.
- Mendukung lebih banyak template laporan dan fallback OCR.
- Menyediakan REST API + autentikasi untuk pemakaian tim.
- Menambahkan observability: latency retrieval, jumlah operand ditolak, dan rasio `NO_DATA_ANSWER`.
- Containerisasi dan dokumentasi deployment untuk lingkungan on-premise.

---

Dibangun dengan Python, `pdfplumber`, `chromadb`, `rank_bm25`, `pandas`, `langchain-core`, Streamlit, dan Ollama.
