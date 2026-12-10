# Fungi-Sense ProSada

Sistem monitoring dan forecasting kumbung jamur tiram berbasis IoT. Sensor di tiap kumbung mengirim suhu, kelembapan, dan CO2 setiap 5 menit. Sistem memprediksi kondisi 5 menit sampai 7 hari ke depan, lalu memberi rekomendasi untuk Exhaust Fan dan Water Sprayer sebelum kondisi masuk status kritis.

Proyek ini dikembangkan oleh tim 4 orang (Alisha, Nadia Nafista, Dayinta, Nurin) untuk platform Fungi-Sense. Data berasal dari 9 kumbung milik 3 klien: Bara Alam Sejahtera, Jamur Restu Bunda, dan Subur Makmur Baru.

## Fitur utama

| Fitur | Keterangan |
|---|---|
| Forecasting multi-horizon | 5–30 menit, 1/3/6 jam, 1/3/7 hari. XGBoost/LightGBM untuk 5 menit–3 hari, CatBoost untuk CO2 +6 jam dan semua +7 hari. |
| Status kondisi | Normal / Peringatan / Kritis mengikuti threshold Skema ProSada. |
| Rekomendasi aktuator | Exhaust Fan dan Water Sprayer, dihitung dari kondisi aktual dan forecast ≤ 30 menit (aksi dini). |
| Simulasi hardware | Tangki air dengan auto-refill, serta deteksi alat rusak dari feedback sensor (FAULT_NO_FLOW, FAULT_NO_CURRENT). |
| Fungi-Sense Assistant | Chatbot (LLM NVIDIA NIM) yang menjawab dari data live, catatan perkembangan harian, dan knowledge base (panduan budidaya, sensor & MQTT). |
| Simulasi end-to-end | `replay.py` memutar ulang data sensor asli seolah 9 ESP32 sedang mengirim data. |

## Arsitektur

```
ESP32 + sensor (suhu, kelembapan, CO2)          scripts/replay.py (simulasi dari CSV)
                 │                                          │
                 └──────────── POST /ingest ────────────────┘
                                   ▼
        FastAPI (forecast_api/) + SQLite (data/fungisense.db)
          ├─ scheduler forecast  → models/gbm, models/catboost
          ├─ status & threshold  → rekomendasi Fan / Sprayer
          └─ Fungi-Sense Assistant (rag/) → NVIDIA NIM + knowledge/
                                   ▼
             Dashboard web  http://localhost:8000
```

Feedback aktuator yang direncanakan (lihat `Forecast_Jamur/knowledge/sensor_feedback_mqtt.md`):

| Sensor | Fungsi | Topik MQTT |
|---|---|---|
| JSN-SR04T | Level air tangki sprayer, memicu auto-refill | `sprayer/tank` |
| YF-S201 | Aliran air sprayer, mendeteksi pompa mati / nozzle mampet | `sprayer/status` |
| ACS712 | Arus motor exhaust fan, mendeteksi kipas mati | `fan/status` |

## Threshold (Skema ProSada)

| Parameter | Kritis bawah | Normal | Kritis atas |
|---|---|---|---|
| Suhu (°C) | ≤ 18 | 22–28 | ≥ 30 |
| Kelembapan (%) | ≤ 70 | 80–90 | ≥ 98 |
| CO2 (ppm) | – | 500–1000 | ≥ 1500 |

Di antara rentang Normal dan Kritis statusnya Peringatan. Aturan aktuator: suhu atau CO2 tinggi → Fan ON; kelembapan rendah → Sprayer ON; kelembapan tinggi → Fan ON dan Sprayer OFF.

## Mulai cepat

Semua perintah dijalankan dari folder `Forecast_Jamur/`. Model dan database simulasi sudah ada di repo, jadi tidak perlu training.

```bash
cd Forecast_Jamur
pip install -r forecast_api/requirements.txt

# Terminal 1: API + dashboard + chatbot
FORECAST_INTERVAL_SEC=5 python3 -m uvicorn forecast_api.main:app --port 8000

# Terminal 2: simulasi data sensor masuk (dipercepat, 1 tick per 2 detik)
python3 scripts/replay.py --interval 2
```

Buka http://localhost:8000.

Chatbot butuh API key NVIDIA. Salin `Forecast_Jamur/.env.example` menjadi `.env`, lalu isi `NVIDIA_API_KEY` (dari [build.nvidia.com](https://build.nvidia.com)) dan `NVIDIA_CHAT_MODEL`. Tanpa `.env`, dashboard tetap jalan.

Panduan langkah demi langkah dan cara mengatasi masalah ada di [Forecast_Jamur/CARA_MENJALANKAN.md](Forecast_Jamur/CARA_MENJALANKAN.md).

## Struktur repositori

```
.
├── README.md                          # Dokumen ini (gambaran umum)
├── Skema ProSada.pdf                  # Skema sistem: threshold & regulasi aktuator
├── Fungi-Sense-Dashboard (2).html     # Prototipe desain dashboard (statis, data contoh)
└── Forecast_Jamur/                    # Aplikasi utama
    ├── README.md                      # Dokumentasi teknis lengkap: data, metodologi, evaluasi model
    ├── CARA_MENJALANKAN.md            # Panduan singkat menjalankan di localhost
    ├── forecast_api/                  # FastAPI: ingest, forecast, status, aksi, dashboard web
    ├── rag/                           # Fungi-Sense Assistant (LLM, tools, retrieval BM25)
    ├── knowledge/                     # Dokumen knowledge base asisten
    ├── models/gbm/                    # Model XGBoost/LightGBM (dari Forecast_Model1)
    ├── models/catboost/               # Model CatBoost (dari Forecast_Model2)
    ├── data/                          # CSV data sensor mentah + database SQLite simulasi
    ├── notebooks/                     # Notebook training & evaluasi model
    ├── scripts/replay.py              # Simulator data IoT
    ├── docs/                          # Rancangan RAG & diagram alur
    └── legacy/app.py                  # Dashboard Streamlit lama (tidak dipakai)
```

## Dokumentasi lanjutan

| Topik | Lokasi |
|---|---|
| Latar belakang, data, metodologi, evaluasi & rekomendasi model per horizon | [Forecast_Jamur/README.md](Forecast_Jamur/README.md) |
| Endpoint API | Bagian "Simulasi lokal" di README teknis, atau http://localhost:8000/docs saat server jalan |
| Rancangan RAG asisten | [Forecast_Jamur/docs/SKEMA_RAG.md](Forecast_Jamur/docs/SKEMA_RAG.md) |
| Diagram alur (preprocessing, API, simulasi, RAG) | [Forecast_Jamur/docs/diagram/](Forecast_Jamur/docs/diagram/) |
| Sensor feedback aktuator & MQTT | [Forecast_Jamur/knowledge/sensor_feedback_mqtt.md](Forecast_Jamur/knowledge/sensor_feedback_mqtt.md) |

## Keterbatasan

- Rekomendasi aktuator bersifat saran. Alat belum dikendalikan otomatis, dan panel hardware di dashboard masih simulasi.
- Forecast +30 hari tidak dipakai (R² negatif). Akurasi +7 hari terbatas karena data harian masih sedikit.
- Model hanya mengenal 3 klien yang ada di data training dan belum bisa dipakai untuk lokasi baru.
- Threshold masih statis per parameter, belum dibedakan per fase pertumbuhan.
