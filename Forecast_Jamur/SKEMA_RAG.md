# Fungi-Sense Assistant: Skema RAG untuk Tanya-Jawab Kondisi Greenhouse

## 1. Latar Belakang

Dashboard Fungi-Sense sudah menampilkan kondisi aktual, forecast 5 menit sampai 7 hari, status Normal/Peringatan/Kritis, dan rekomendasi aktuator (Exhaust Fan, Water Sprayer). Namun stakeholder masih harus menafsirkan sendiri angka-angka tersebut: *kenapa* sebuah kumbung disarankan menyalakan fan, *apa* dampaknya ke jamur, dan *langkah apa* yang perlu dicek di lapangan.

**Fungi-Sense Assistant** adalah asisten tanya-jawab berbasis RAG (*Retrieval-Augmented Generation*) di dalam dashboard. Asisten menjawab dengan menggabungkan dua sumber:

1. **Pengetahuan statis** (SOP budidaya, regulasi threshold, dokumentasi model), diambil lewat pencarian dokumen (RAG).
2. **Data live** (kondisi aktual, forecast, rekomendasi aktuator), diambil langsung dari API Fungi-Sense lewat *tool calling*.

Data sensor mentah **tidak** dimasukkan ke vector store karena berubah setiap 5 menit; nilai terkini selalu diambil langsung dari API supaya angka yang dijawab sama dengan yang tampil di dashboard.

> **Pembaruan (sudah diimplementasikan):** sumber dokumen utama untuk retrieval adalah **catatan perkembangan yang dibuat otomatis dari data dashboard sendiri** (bagian 4A), sehingga asisten bisa memantau perkembangan tiap kumbung dari waktu ke waktu tanpa menunggu dokumen SOP. Dokumen SOP tetap bisa ditambahkan nanti sebagai sumber kedua.

## 2. Contoh Pertanyaan yang Harus Bisa Dijawab

| Jenis | Contoh | Sumber jawaban |
|---|---|---|
| Kondisi live | "Kumbung mana yang sekarang perlu menyalakan fan?" | Tool `get_actions` |
| Penjelasan | "Kenapa Subur Makmur Baru Kumbung 1 disarankan menyalakan fan?" | Tool `get_actions` + dokumen regulasi |
| Prediksi | "Apakah CO₂ Jamur Restu Bunda Kumbung 2 akan kritis dalam 6 jam?" | Tool `get_forecast` |
| Pengetahuan | "Berapa kelembapan ideal untuk fase pembentukan tubuh buah?" | Dokumen SOP |
| Model | "Seberapa akurat forecast +7 hari?" | README (evaluasi & keterbatasan) |
| Di luar cakupan | "Berapa harga jual jamur tiram?" | Jawab tidak tahu (tidak ada di sumber) |

## 3. Arsitektur

```
                         ┌────────────────────────────────────────┐
Pertanyaan (dashboard) ─►│ POST /chat  (FastAPI, satu proses dgn  │
                         │            API forecast yang sudah ada)│
                         └───────────────┬────────────────────────┘
                                         │
              ┌──────────────────────────┼───────────────────────────┐
              ▼                          ▼                           ▼
   1. Retrieval dokumen       2. LLM (NVIDIA NIM)           3. Tools data live
   ┌───────────────────┐      ┌──────────────────┐      ┌────────────────────────┐
   │ Embedding query    │      │ System prompt +  │─────►│ get_status(device)     │
   │ → vector store     │─────►│ potongan dokumen │◄─────│ get_forecast(device,..)│
   │ + BM25 (hybrid)    │      │ + hasil tools    │      │ get_actions(device)    │
   │ → top-k potongan   │      └────────┬─────────┘      └────────────────────────┘
   └───────────────────┘               │                 (endpoint /status,
            ▲                           ▼                  /forecast, /actions)
            │                 Jawaban + daftar sumber
   ┌────────┴──────────┐
   │ Ingestion (offline)│  PDF/MD/DOCX → teks → chunk → embedding → simpan
   └───────────────────┘
```

## 4. Komponen

| No | Komponen | Pilihan | Keterangan |
|---|---|---|---|
| 1 | Sumber pengetahuan | `Skema ProSada.pdf`, `README.md`, SOP budidaya (dari tempat magang) | Kualitas jawaban paling ditentukan oleh dokumen ini |
| 2 | Parser dokumen | `pypdf` (PDF), baca langsung (MD), `python-docx` (DOCX) | Menyimpan metadata: nama file, halaman, judul bagian |
| 3 | Chunking | 400–600 token per potongan, overlap ±80 token, dipotong per judul bagian | Tabel regulasi jangan terpotong di tengah |
| 4 | Embedding | **Utama:** `BAAI/bge-m3` lokal (gratis, mendukung Bahasa Indonesia). **Alternatif:** embedding NVIDIA NIM bila tersedia di akun | Lihat catatan ketersediaan di bagian 6 |
| 5 | Vector store | `sqlite-vec` (satu file dgn `fungisense.db`) atau Chroma lokal | Dokumen sedikit, tidak butuh server terpisah |
| 6 | Retriever | Hybrid: vektor + BM25, top-k = 5 | BM25 penting untuk angka/istilah persis ("1500 ppm", "exhaust fan") |
| 7 | Reranker (opsional) | Reranker NVIDIA NIM bila tersedia, atau lewati dulu | Ditambahkan hanya bila retrieval kurang tepat |
| 8 | LLM | Model chat di **NVIDIA NIM** (build.nvidia.com) yang mendukung *tool calling* | Endpoint OpenAI-compatible, model bisa diganti lewat `.env` |
| 9 | Tools | `get_status`, `get_forecast`, `get_actions`, `search_monitoring` | Membungkus endpoint API yang sudah ada + pencarian catatan perkembangan |
| 10 | Prompt & guardrail | Lihat bagian 8 | Wajib menyebut sumber; tidak mengarang |
| 11 | Antarmuka | Panel chat di `dashboard.html` → `POST /chat` | Riwayat percakapan disimpan per sesi browser |
| 12 | Evaluasi | 20–30 pasangan pertanyaan + jawaban acuan | Lihat bagian 10 |

## 4A. Catatan Perkembangan Otomatis (sumber retrieval yang sudah berjalan)

Dibuat oleh `rag/monitoring.py` dari tabel `sensor_readings` dan `forecast_log`, disimpan di tabel `monitor_docs` (`fungisense.db`), diperbarui inkremental oleh scheduler API paling sering tiap 30 detik.

| Jenis | Isi | Contoh judul |
|---|---|---|
| `harian` | Rata-rata/min/maks per parameter, % waktu Normal/Peringatan/Kritis, perubahan vs hari sebelumnya, jumlah kejadian, rekomendasi aktuator yang muncul, akurasi forecast +30 menit & +1 jam hari itu (MAE) | `Ringkasan 2026-07-25` |
| `kejadian` | Periode parameter keluar rentang normal: mulai–selesai, durasi, nilai puncak/terendah, level, rekomendasi tindakan (periode yang terpisah ≤ 15 menit digabung) | `Suhu Peringatan terlalu tinggi 12:00` |

Retrieval (`search_monitoring`): filter metadata (kumbung, rentang tanggal, jenis) → BM25 atas teks → di antara catatan yang sama relevan (≥ 75% skor tertinggi) yang terbaru didahulukan. Bila pertanyaan menyebut parameter (suhu/kelembapan/CO₂), catatan kejadian dibatasi ke parameter itu. Embedding belum diperlukan karena catatan terstruktur per kumbung & tanggal.

Endpoint: `GET /monitoring` (dipakai panel "Catatan perkembangan" di dashboard) dan `POST /monitoring/rebuild` (bangun ulang semua catatan).

## 4B. Knowledge Base Dokumen (sudah diimplementasikan)

| Dokumen | Isi | Chunk |
|---|---|---|
| `knowledge/budidaya-jamur-tiram.pdf` | Panduan budidaya jamur tiram (10 hal.): kumbung, baglog, kondisi optimal, panen, hama & penyakit | 40 |
| `knowledge/kalibrasi_pdf_dashboard.md` | Dibuat otomatis oleh `rag/calibration.py`: perbandingan angka PDF dengan threshold & aturan aktuator dashboard + statistik kondisi kumbung vs panduan (diperbarui tiap 5 menit) | 6 |

Pipeline (`rag/knowledge.py`): ekstraksi `pypdf` (mode layout) → pembersihan teks ganda khas PDF hasil kompresi → chunk ±220 kata per judul bagian (halaman dicatat untuk sitasi) → tabel `knowledge_chunks` → BM25 dengan pemotongan akhiran ringan (-nya, -lah, -kah, -pun); dokumen kalibrasi dibatasi 1 potongan per pencarian. Tool asisten: `search_knowledge`.

Hasil kalibrasi utama: kelembapan ideal PDF (80–90%) = Normal dashboard; suhu optimal PDF (25–26°C) berada di dalam Normal dashboard (22–28°C), sehingga dipakai sebagai target optimal; batas risiko baglog kering PDF (suhu > 28°C & kelembapan < 70%) sama dengan batas status dashboard; CO₂ di PDF tanpa angka (hanya dampak). Threshold dashboard tidak diubah.

## 5. Alur Kerja

### 5.1 Ingestion (sekali, atau setiap dokumen berubah)

1. Kumpulkan dokumen ke folder `knowledge/`.
2. Ekstrak teks per halaman/bagian, simpan metadata (`source`, `page`, `section`).
3. Potong menjadi chunk sesuai aturan di atas.
4. Hitung embedding tiap chunk, simpan ke vector store bersama teks dan metadata.
5. Bangun indeks BM25 dari teks yang sama.

### 5.2 Menjawab pertanyaan

1. Dashboard mengirim `{ "question": ..., "device_id": <kumbung yang sedang dipilih> }` ke `POST /chat`.
2. Server mengambil top-5 chunk relevan (hybrid search).
3. Server memanggil LLM dengan: system prompt, chunk dokumen, pertanyaan, dan definisi tools.
4. Bila LLM meminta data live, server menjalankan tool (memanggil `/status`, `/forecast`, `/actions` secara internal) lalu mengirim hasilnya kembali ke LLM.
5. LLM menghasilkan jawaban akhir beserta sumber (nama dokumen/halaman dan/atau "data live pukul HH:MM").
6. Dashboard menampilkan jawaban dan sumbernya.

## 6. Token & Konfigurasi dari NVIDIA

### 6.1 Token yang perlu diambil

Cukup **satu token**:

| Variabel | Diambil dari | Bentuk | Dipakai untuk |
|---|---|---|---|
| `NVIDIA_API_KEY` | [build.nvidia.com](https://build.nvidia.com) → login (NVIDIA Developer Program) → pilih model → **Get API Key** | `nvapi-...` | LLM chat (wajib); embedding & reranker NVIDIA (opsional) |

Langkah:

1. Buka build.nvidia.com, login/daftar akun NVIDIA Developer (bisa diminta verifikasi nomor HP).
2. Buka halaman salah satu model chat, klik **Get API Key** / **Generate Key**.
3. Salin key `nvapi-...`, simpan ke file `.env` (jangan di-commit, jangan ditulis di kode).
4. Uji key sekali dengan satu request chat sebelum dipakai (ada laporan key baru yang bisa melihat daftar model tetapi request chat gagal).

Token lain **tidak diperlukan** untuk konfigurasi utama: embedding `bge-m3` berjalan lokal dan modelnya publik (tanpa token Hugging Face).

### 6.2 Isi `.env`

```bash
# Wajib
NVIDIA_API_KEY=nvapi-xxxxxxxxxxxxxxxx
NVIDIA_BASE_URL=https://integrate.api.nvidia.com/v1

# Model chat: pilih dari katalog build.nvidia.com yang mendukung tool calling
NVIDIA_CHAT_MODEL=<id-model, contoh format: vendor/nama-model>

# Embedding: "local" (bge-m3) atau id model embedding NVIDIA bila tersedia di akun
EMBEDDING_BACKEND=local
LOCAL_EMBEDDING_MODEL=BAAI/bge-m3

# Opsional: reranker NVIDIA (kosongkan untuk tidak memakai reranker)
NVIDIA_RERANK_MODEL=
```

### 6.3 Catatan ketersediaan (dicek Oktober 2026)

- Base URL chat & embedding NVIDIA: `https://integrate.api.nvidia.com/v1` (format OpenAI). Endpoint reranker memakai host berbeda (`https://ai.api.nvidia.com/v1/retrieval/...`).
- Batas free tier yang umum dilaporkan: **±40 request/menit** (sebagian sumber menyebut juga ±10.000 request/hari). Satu pertanyaan bisa memakan 2–3 request (panggilan awal + tool + jawaban akhir), jadi cukup untuk demo.
- Daftar model gratis **sering berubah** (model bisa ditambah/dihapus dalam hitungan minggu), karena itu id model disimpan di `.env`, bukan di kode.
- Model embedding dan reranker NVIDIA belum tentu tersedia di free tier, dan setidaknya satu reranker (`llama-3.2-nv-rerankqa-1b-v2`) diumumkan *deprecated*. Karena itu embedding default memakai `bge-m3` lokal.
- Free tier ditujukan untuk pengembangan/uji coba; penggunaan produksi memerlukan lisensi NVIDIA AI Enterprise.
- **Privasi:** input/output di free tier dapat direkam oleh NVIDIA untuk peningkatan produk. Jangan kirim dokumen internal tempat magang yang bersifat rahasia tanpa izin.

## 7. Estimasi Token per Pertanyaan

| Bagian | Perkiraan |
|---|---|
| System prompt + definisi tools | ±800 token |
| 5 chunk dokumen × ±500 token | ±2.500 token |
| Hasil tools (status/forecast/actions satu kumbung) | ±500–1.500 token |
| Pertanyaan + riwayat singkat (3 giliran terakhir) | ±500 token |
| **Total input** | **±4.000–5.500 token** |
| Output jawaban | ±200–500 token |

Free tier NVIDIA dibatasi per request, bukan per token, jadi angka ini dipakai untuk memastikan konteks muat di model yang dipilih (pilih model dengan context window ≥ 16k token).

## 8. Prompt & Guardrail

System prompt memuat aturan berikut:

1. Jawab dalam Bahasa Indonesia, singkat dan operasional.
2. Gunakan **hanya** informasi dari potongan dokumen dan hasil tools. Bila tidak ada, katakan tidak tahu.
3. Angka kondisi/forecast **wajib** berasal dari tools, bukan dari ingatan model atau dokumen.
4. Selalu cantumkan sumber: nama dokumen + halaman/bagian, atau "data live <waktu data terakhir>".
5. Untuk tindakan pada alat (fan/sprayer), tegaskan bahwa itu **rekomendasi** dan perlu konfirmasi operator, terutama di dekat ambang CO₂ (lihat catatan reliabilitas CO₂ di README).
6. Sebutkan keterbatasan bila menjawab tentang forecast +7 hari (akurasi rendah karena data harian sedikit).

## 9. Definisi Tools

| Tool | Parameter | Memanggil | Kembalian |
|---|---|---|---|
| `get_status` | `device_id` (opsional) | `GET /status` | Nilai aktual + status + tindakan per parameter |
| `get_forecast` | `device_id`, `param` (opsional), `horizon` (opsional) | `GET /forecast` | Nilai prediksi, waktu target, status, sumber model |
| `get_actions` | `device_id` (opsional) | `GET /actions` | Rekomendasi Exhaust Fan & Water Sprayer + alasan |
| `search_monitoring` | `query`, `device_id`, `date_from`, `date_to`, `kind` (semua opsional) | `GET /monitoring` | Catatan perkembangan harian / kejadian |

Daftar device dan nama kumbung dimasukkan ke system prompt supaya model bisa memetakan "Jamur Restu Bunda Kumbung 2" → `device_id = 6`.

## 10. Evaluasi

| Aspek | Cara ukur | Target awal |
|---|---|---|
| Retrieval | Untuk tiap pertanyaan uji, apakah chunk acuan masuk top-5 | ≥ 80% |
| Ketepatan jawaban | Dinilai manual (benar / sebagian / salah) terhadap jawaban acuan | ≥ 80% benar |
| Angka live | Angka di jawaban sama dengan `/status` / `/forecast` saat itu | 100% |
| Menolak di luar cakupan | Pertanyaan yang tidak ada di sumber dijawab "tidak tahu" | 100% |
| Sumber | Setiap jawaban mencantumkan sumber | 100% |

Set uji disimpan di `rag/eval_questions.csv` (kolom: pertanyaan, jawaban acuan, sumber acuan).

## 11. Rencana Struktur File

```
Forecast_Jamur/
├── knowledge/                 # Dokumen sumber (PDF/MD/DOCX)
├── rag/
│   ├── ingest.py              # Parsing, chunking, embedding, simpan ke vector store
│   ├── retriever.py           # Hybrid search (vektor + BM25)
│   ├── tools.py               # get_status / get_forecast / get_actions
│   ├── llm.py                 # Klien NVIDIA NIM (OpenAI-compatible) + loop tool calling
│   ├── prompts.py             # System prompt & aturan guardrail
│   └── eval_questions.csv     # Set uji
├── forecast_api/main.py       # + endpoint POST /chat
├── forecast_api/static/dashboard.html   # + panel chat
└── .env                       # NVIDIA_API_KEY dkk (tidak di-commit)
```

Tambahan library: `openai` (klien untuk endpoint NVIDIA), `sentence-transformers` (bge-m3), `sqlite-vec` atau `chromadb`, `rank-bm25`, `pypdf`, `python-dotenv`.

## 12. Tahapan Pengerjaan

| Tahap | Isi | Hasil |
|---|---|---|
| 1 | Ambil `NVIDIA_API_KEY`, uji satu request chat, pilih model yang mendukung tool calling | Key & model siap |
| 2 | Tools ke API live + LLM, tanpa dokumen | Asisten bisa menjawab pertanyaan kondisi live |
| 3 | Ingestion Skema ProSada + README, retrieval hybrid | Asisten bisa menjelaskan aturan & model |
| 4 | Tambah SOP budidaya dari tempat magang | Jawaban pengetahuan budidaya |
| 5 | Panel chat di dashboard | Bisa dipakai dari browser |
| 6 | Evaluasi dengan set uji, perbaiki chunking/prompt | Laporan akurasi asisten |

## 13. Risiko & Catatan

- **Model NVIDIA gratis bisa hilang dari katalog:** id model di `.env` supaya mudah diganti tanpa ubah kode.
- **Rate limit (±40 request/menit):** cukup untuk demo; tambahkan pesan "coba lagi" bila kena batas.
- **Halusinasi angka:** dicegah dengan aturan "angka hanya dari tools" dan pengecekan evaluasi aspek angka live.
- **Kerahasiaan dokumen:** free tier dapat merekam input; gunakan dokumen yang boleh dibagikan, atau minta izin tempat magang.
- **Dokumen SOP belum ada:** tahap 2–3 tetap bisa berjalan dengan Skema ProSada + README.
