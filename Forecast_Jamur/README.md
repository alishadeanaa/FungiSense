# Fungi-Sense Greenhouse Forecasting & Alert System

Sistem forecasting kondisi lingkungan greenhouse (suhu, kelembapan, CO2) untuk fitur **greenhouse monitoring** di platform Fungi-Sense, AI-powered IoT untuk pertanian.

Proyek ini dibangun untuk menggantikan pendekatan monitoring yang murni **reaktif** (alert baru muncul setelah ambang batas terlewati) menjadi **proaktif**, dengan memprediksi kondisi lingkungan mulai dari 5 menit hingga 30 hari ke depan, sehingga tindakan pencegahan (menyalakan sprayer, exhaust fan, dsb) bisa diambil sebelum kondisi kritis terjadi.

> **Status:** Revisi final. Dikembangkan oleh tim 4 orang (Alisha, Nadia Nafista, Dayinta, Nurin). Dua notebook forecasting dikerjakan secara paralel dan independen, lalu hasilnya dikonsolidasikan dan diverifikasi silang. **Kedua notebook, `Forecast_Model1.ipynb` dan `Forecast_Model2.ipynb`, saling melengkapi dan sama-sama setara untuk dipakai di produksi**, bukan yang satu cadangan dari yang lain. Rekomendasi model final per parameter & horizon sudah ditetapkan dan siap diintegrasikan ke web.

---

## Mulai Cepat

Langkah menjalankan dashboard Fungi-Sense, simulasi data sensor, dan chatbot di laptop (localhost). Semua perintah dijalankan dari folder `Forecast_Jamur/`. Versi ringkas: [CARA_MENJALANKAN.md](CARA_MENJALANKAN.md).

### Persiapan (sekali saja)

1. Install library:
   ```bash
   cd ~/forecast/Forecast_Jamur
   pip install -r forecast_api/requirements.txt
   ```
2. Siapkan model. Lewati langkah ini bila folder `models/latest/` dan `model_tersimpan/` sudah ada.
   ```bash
   python3 train_models.py --csv data-1785322750352.csv
   ```
3. (Opsional, untuk chatbot) salin `.env.example` menjadi `.env`, lalu isi:
   ```bash
   NVIDIA_API_KEY=nvapi-...                                  # dari build.nvidia.com → Get API Key
   NVIDIA_CHAT_MODEL=nvidia/nemotron-3.5-lightning-30b-a3b
   ```
   Tanpa `.env`, dashboard tetap berjalan; hanya chatbot yang tidak aktif.

### Menjalankan

Buka dua terminal.

**Terminal 1: server (API, dashboard, chatbot)**
```bash
cd ~/forecast/Forecast_Jamur
GBM_DIR=. CATBOOST_DIR=model_tersimpan FORECAST_INTERVAL_SEC=5 python3 -m uvicorn forecast_api.main:app --port 8000
```
Tunggu sampai muncul `Uvicorn running on http://127.0.0.1:8000`.

**Terminal 2: simulasi data sensor masuk**
```bash
cd ~/forecast/Forecast_Jamur
python3 replay.py --csv data-1785322750352.csv --interval 2
```
Replay mengirim riwayat awal sekaligus, lalu satu data per 5 menit simulasi setiap 2 detik (±1,5 jam sampai data habis). Pakai `--interval 300` untuk kecepatan asli.

**Buka browser:** [http://localhost:8000](http://localhost:8000)

| Halaman | Isi |
|---|---|
| Dashboard (ikon pertama) | Kondisi & forecast per kumbung, rekomendasi Exhaust Fan / Water Sprayer, catatan perkembangan |
| Evaluasi (ikon kedua) | Metrik model dan kalibrasi dengan panduan budidaya jamur tiram |
| Dataset (ikon ketiga) | Progres pengumpulan data per kumbung |
| Tombol "Tanya Asisten" (kanan bawah) | Chatbot tanya-jawab kondisi kumbung, perkembangan, dan panduan budidaya |

### Menghentikan

Tekan `Ctrl + C` di Terminal 1 dan Terminal 2. Data simulasi tetap tersimpan di `fungisense.db`.

### Mengulang simulasi dari awal

Saat replay selesai (data sampai 29 Juli 2026), angka di dashboard berhenti bergerak. Untuk mengulang:
1. Hentikan server (`Ctrl + C` di Terminal 1).
2. Hapus database simulasi: `rm fungisense.db*`
3. Jalankan lagi Terminal 1, lalu Terminal 2.

Untuk melanjutkan replay yang terhenti di tengah tanpa menghapus data, mulai dari waktu data terakhir:
```bash
python3 replay.py --csv data-1785322750352.csv --interval 2 --start "2026-07-26 16:55" --no-warmup
```

### Jika ada masalah

| Gejala | Penyebab & solusi |
|---|---|
| `address already in use` | Server lain masih memakai port 8000. Hentikan server tersebut, atau jalankan dengan `--port 8001` lalu buka `http://localhost:8001` dan tambahkan `--api http://localhost:8001` pada replay. |
| Dashboard: "Server tidak terhubung" | Terminal 1 belum berjalan atau berhenti. Jalankan lagi, lalu muat ulang halaman. |
| Grafik forecast kosong | File model belum ada. Jalankan `train_models.py` (langkah Persiapan 2), lalu `curl -X POST localhost:8000/models/reload`. |
| Angka dashboard tidak bergerak | Replay belum dijalankan atau datanya sudah habis. Lihat "Mengulang simulasi dari awal". |
| Chatbot: "NVIDIA_API_KEY belum diisi" / "ditolak" | Isi atau perbarui key di `.env`. Tidak perlu restart server. |
| Chatbot: "Model … tidak ditemukan" | `NVIDIA_CHAT_MODEL` harus berisi nama model (mis. `nvidia/nemotron-3.5-lightning-30b-a3b`), bukan API key. |
| Chatbot: batas request tercapai | Kuota gratis NVIDIA ±40 request/menit. Tunggu sebentar lalu coba lagi. |

Penjelasan lengkap endpoint dan opsi ada di [Simulasi lokal](#simulasi-lokal-api--dashboard-fungi-sense-localhost).

---

## Daftar Isi

- [Mulai Cepat](#mulai-cepat)
- [Latar Belakang](#latar-belakang)
- [Mengapa Forecasting, Bukan If-Else?](#mengapa-forecasting-bukan-if-else)
- [Tim & Kontribusi](#tim--kontribusi)
- [Dua Notebook, Saling Melengkapi dan Setara untuk Produksi](#dua-notebook-saling-melengkapi-dan-setara-untuk-produksi)
- [Rekomendasi Model Final (Dipakai di Web)](#rekomendasi-model-final-dipakai-di-web)
- [Arsitektur Forecasting](#arsitektur-forecasting)
- [Data](#data)
- [Metodologi](#metodologi)
- [Sistem Alert](#sistem-alert)
- [Evaluasi Model](#evaluasi-model)
- [Tabel Evaluasi Gabungan Lengkap](#tabel-evaluasi-gabungan-lengkap)
- [Perbandingan Lengkap 6 Algoritma (Horizon 15 & 30 Menit)](#perbandingan-lengkap-6-algoritma-horizon-15--30-menit)
- [Insight Kunci dari Laporan Evaluasi](#insight-kunci-dari-laporan-evaluasi)
- [Catatan Khusus: Reliabilitas CO2](#catatan-khusus-reliabilitas-co2)
- [Kapan Pakai Notebook / Model yang Mana](#kapan-pakai-notebook--model-yang-mana)
- [Dashboard](#dashboard)
- [Struktur Proyek](#struktur-proyek)
- [Cara Menjalankan](#cara-menjalankan)
- [Model Versioning & Retraining](#model-versioning--retraining)
- [Output / Artefak](#output--artefak)
- [Keterbatasan](#keterbatasan)
- [Roadmap](#roadmap)
- [Referensi](#referensi)

---

## Latar Belakang

Fungi-Sense memantau kondisi lingkungan budidaya (suhu, kelembapan, CO2) secara real-time lewat sensor IoT yang terpasang di tiap kumbung/greenhouse klien (Bara Alam Sejahtera, Jamur Restu Bunda, Subur Makmur Baru). Sistem yang berjalan sekarang bersifat reaktif:

```
sensor kirim data → cek masuk range threshold (Normal/Peringatan/Kritis) → jika lewat batas, alert/aktuator dinyalakan
```

Masalah pendekatan ini:

- **Delay effect**, efek aktuator (sprayer/fan) baru terasa beberapa menit setelah dinyalakan, sehingga kondisi keburu memburuk (overshoot) sebelum efeknya terasa.
- **False alarm**, noise sensor sesaat bisa memicu alert yang sebenarnya tidak perlu.
- **Tidak ada antisipasi**, operator baru tahu kondisi kritis setelah terjadi, bukan sebelumnya.

## Mengapa Forecasting, Bukan If-Else?

Aturan sederhana `if suhu > 28: nyalakan_fan` tidak cukup karena:

| Masalah | Penjelasan |
|---|---|
| **Efek tunda** | Aktuator butuh waktu untuk memberi efek; reaksi setelah ambang terlewati selalu "telat satu langkah". |
| **Osilasi (hunting)** | Satu angka threshold bikin aktuator nyala-mati berulang di sekitar angka itu. Solusinya pakai *hysteresis band* (rentang, bukan satu angka), sesuai desain threshold Fungi-Sense yang sudah memakai Min/Maks Peringatan & Min/Maks Kritis. |
| **Interaksi antar-variabel** | Suhu, kelembapan, dan CO2 saling memengaruhi; if-else linear sulit menangkap pola gabungan ini. |

Solusi: **forecasting**, prediksi kondisi X menit/jam/hari ke depan, supaya tindakan diambil *sebelum* kondisi kritis terjadi.

## Tim & Kontribusi

Sistem ini dikembangkan oleh tim Greenhouse Monitoring Fungi-Sense yang terdiri dari 4 orang: **Alisha**, **Nadia Nafista**, **Dayinta**, dan **Nurin**. Dua notebook forecasting dikerjakan secara paralel dengan pendekatan dan fokus horizon yang berbeda, lalu hasilnya disatukan lewat proses konsolidasi dan verifikasi silang:

| Penyusun | Notebook | Fokus Kerja |
|---|---|---|
| **Tim Fungi-Sense** | `Forecast_Model1.ipynb` | Perbandingan menyeluruh 6 algoritma (Linear Regression, Random Forest, XGBoost, XGBoost Tuned, LightGBM, LSTM) untuk membuktikan pilihan model produksi secara empiris; model produksi multi-horizon 5 menit–3 hari; breakdown performa per kumbung/perusahaan; evaluasi MAPE eksplisit; confidence interval (quantile regression); model versioning & `retrain_all()`; dashboard Streamlit prototipe |
| **Nadia Nafista** | `Forecast_Model2.ipynb` | Model CatBoost dengan cakupan horizon terpanjang di proyek ini (hingga 30 hari), pipeline preprocessing & gap detection independen, sistem klasifikasi status alert (AMAN/WASPADA/BAHAYA) multi-horizon, fungsi backend `predict_status_multi_horizon()`, dashboard ringkas lintas perusahaan |

Kedua notebook memakai **sumber data mentah yang sama** (`data-1785322750352.csv`), sehingga hasilnya bisa dibandingkan secara adil dan digabung menjadi satu rekomendasi model yang solid, bukan dua proyek terpisah yang kebetulan mirip.

## Dua Notebook, Saling Melengkapi dan Setara untuk Produksi

Ini poin penting yang perlu ditegaskan: **`Forecast_Model1.ipynb` dan `Forecast_Model2.ipynb` bukan versi kompetisi di mana satu "menang" dan satu "kalah" secara keseluruhan.** Keduanya valid dan layak produksi, hanya unggul di area yang berbeda:

- **`Forecast_Model1.ipynb` lebih kuat di horizon pendek-menengah (5 menit–3 hari)** karena melakukan perbandingan penuh 6 algoritma sehingga pemilihan model produksinya teruji secara empiris, bukan asumsi satu algoritma saja. Notebook ini juga satu-satunya yang punya breakdown per lokasi, confidence interval, dan model versioning, kebutuhan penting untuk operasional harian.
- **`Forecast_Model2.ipynb` satu-satunya yang mencakup horizon 7 dan 30 hari**, plus punya sistem klasifikasi alert status yang sudah terintegrasi langsung ke output prediksi (bukan langkah terpisah). Untuk kebutuhan perencanaan jangka panjang dan sistem alert siap pakai, notebook ini yang jadi rujukan utama.

Dengan kata lain: **kalau cuma dipakai satu, ada horizon atau kapabilitas yang hilang.** Justru karena dikerjakan independen dengan sudut pendekatan berbeda, hasil akhirnya saling menutup celah satu sama lain, dan sistem final web idealnya memanggil **kombinasi model dari keduanya**, bukan memilih salah satu.

## Rekomendasi Model Final (Dipakai di Web)

Berdasarkan [Laporan Evaluasi Model](#referensi) yang mengonsolidasikan dan memverifikasi silang kedua notebook, berikut model yang direkomendasikan untuk dipakai di sistem produksi/web per parameter dan horizon:

### Temperature, XGBoost unggul di seluruh horizon yang bisa dibandingkan

| Horizon | Model Terpilih | Sumber | RMSE | MAE | MAPE | R² |
|---|---|---|---|---|---|---|
| +5 menit | XGBoost | `Forecast_Model1` | 0.0576 | 0.0480 | 0.20% | 0.9988 |
| +10 menit | XGBoost | `Forecast_Model1` | 0.0761 | 0.0604 | 0.25% | 0.9978 |
| +15 menit | XGBoost Tuned | `Forecast_Model1` | 0.0871 | 0.0676 | 0.28% | 0.9972 |
| +20 menit | XGBoost | `Forecast_Model1` | 0.0950 | 0.0731 | 0.31% | 0.9966 |
| +25 menit | XGBoost | `Forecast_Model1` | 0.1003 | 0.0765 | 0.32% | 0.9962 |
| +30 menit | XGBoost | `Forecast_Model1` | 0.1041 | 0.0791 | 0.33% | 0.9959 |
| +1 jam | XGBoost | `Forecast_Model1` | 0.0864 | 0.0635 | 0.27% | 0.9972 |
| +3 jam | XGBoost | `Forecast_Model1` | 0.1105 | 0.0833 | 0.35% | 0.9954 |
| +6 jam | XGBoost | `Forecast_Model1` | 0.1373 | 0.1059 | 0.45% | 0.9930 |
| +1 hari | XGBoost | `Forecast_Model1` | 0.1321 | 0.1065 | 0.44% | 0.9809 |
| +3 hari | XGBoost | `Forecast_Model1` | 0.1251 | 0.0975 | 0.41% | 0.9831 |
| +7 hari | CatBoost *(satu-satunya sumber)* | `Forecast_Model2` | 0.126 | 0.101 | 0.43% | 0.946 |
| +30 hari | CatBoost *(satu-satunya sumber, R² negatif)* | `Forecast_Model2` | 0.114 | 0.091 | 0.39% | -0.112 |

### Humidity, LightGBM/XGBoost unggul di horizon menit-jam, XGBoost sangat kuat di horizon harian

| Horizon | Model Terpilih | Sumber | RMSE | MAE | MAPE | R² |
|---|---|---|---|---|---|---|
| +5 menit | XGBoost | `Forecast_Model1` | 0.5304 | 0.4580 | 0.54% | 0.9232 |
| +10 menit | XGBoost | `Forecast_Model1` | 0.6108 | 0.5066 | 0.60% | 0.8981 |
| +15 menit | LightGBM | `Forecast_Model1` | 0.6344 | 0.5225 | 0.61% | 0.8901 |
| +20 menit | XGBoost | `Forecast_Model1` | 0.6432 | 0.5282 | 0.62% | 0.8870 |
| +25 menit | XGBoost | `Forecast_Model1` | 0.6471 | 0.5311 | 0.62% | 0.8856 |
| +30 menit | XGBoost | `Forecast_Model1` | 0.6484 | 0.5319 | 0.63% | 0.8851 |
| +1 jam | XGBoost | `Forecast_Model1` | 0.3198 | 0.2551 | 0.30% | 0.9693 |
| +3 jam | XGBoost | `Forecast_Model1` | 0.3207 | 0.2558 | 0.30% | 0.9691 |
| +6 jam | XGBoost | `Forecast_Model1` | 0.3235 | 0.2581 | 0.30% | 0.9685 |
| +1 hari | XGBoost | `Forecast_Model1` | 0.0659 | 0.0545 | 0.06% | 0.9986 |
| +3 hari | XGBoost | `Forecast_Model1` | 0.0656 | 0.0540 | 0.06% | 0.9986 |
| +7 hari | CatBoost *(satu-satunya sumber)* | `Forecast_Model2` | 0.113 | 0.085 | 0.10% | 0.991 |
| +30 hari | CatBoost *(satu-satunya sumber, R² negatif)* | `Forecast_Model2` | 0.055 | 0.045 | 0.05% | -0.110 |

### Carbondioxide (CO2), LightGBM/XGBoost unggul hampir di semua horizon, CatBoost sedikit lebih baik khusus di +6 jam

| Horizon | Model Terpilih | Sumber | RMSE | MAE | MAPE | R² |
|---|---|---|---|---|---|---|
| +5 menit | XGBoost | `Forecast_Model1` | 8.889 | 7.639 | 1.07% | 0.9870 |
| +10 menit | XGBoost | `Forecast_Model1` | 11.379 | 9.312 | 1.31% | 0.9786 |
| +15 menit | LightGBM | `Forecast_Model1` | 12.724 | 10.360 | 1.46% | 0.9733 |
| +20 menit | XGBoost | `Forecast_Model1` | 13.526 | 10.982 | 1.54% | 0.9698 |
| +25 menit | XGBoost | `Forecast_Model1` | 14.006 | 11.365 | 1.60% | 0.9676 |
| +30 menit | LightGBM | `Forecast_Model1` | 14.286 | 11.588 | 1.63% | 0.9663 |
| +1 jam | XGBoost | `Forecast_Model1` | 10.075 | 8.115 | 1.14% | 0.9829 |
| +3 jam | XGBoost | `Forecast_Model1` | 10.285 | 8.244 | 1.16% | 0.9822 |
| +6 jam | CatBoost *(selisih ~0.8% dari XGBoost, praktis setara)* | `Forecast_Model2` | 10.257 | 8.196 | 1.15% | 0.982 |
| +1 hari | XGBoost | `Forecast_Model1` | 2.922 | 2.228 | 0.31% | 0.9985 |
| +3 hari | XGBoost | `Forecast_Model1` | 2.942 | 2.352 | 0.32% | 0.9985 |
| +7 hari | CatBoost *(satu-satunya sumber)* | `Forecast_Model2` | 11.383 | 7.382 | 0.96% | 0.973 |
| +30 hari | CatBoost *(satu-satunya sumber, R² negatif)* | `Forecast_Model2` | 4.590 | 3.439 | 0.51% | -1.861 |

**Ringkasan keputusan integrasi web:**
- Horizon **5 menit – 3 hari**: panggil model dari `Forecast_Model1.ipynb` (`models/latest/`), didominasi XGBoost, dengan LightGBM menang tipis di beberapa titik humidity/CO2.
- Horizon **6 jam untuk CO2**: boleh pakai CatBoost atau XGBoost, selisihnya (~0.8%) secara praktis diabaikan.
- Horizon **7 & 30 hari**: panggil model CatBoost dari `Forecast_Model2.ipynb`, ini bukan "opsi cadangan", tapi memang satu-satunya notebook yang membangun horizon ini, jadi wajib dipakai untuk kebutuhan forecast jangka panjang.
- Horizon **+30 hari untuk ketiga parameter perlu diberi keterangan keterbatasan yang jelas di UI** (R² negatif di ketiga parameter), lihat [Keterbatasan](#keterbatasan), bukan berarti tidak dipakai sama sekali, tapi jangan ditampilkan sebagai angka akurasi yang meyakinkan tanpa konteks.
- Dokumen kerja detail pemilihan model untuk kebutuhan integrasi web: lihat [Referensi](#referensi).

## Arsitektur Forecasting

Sistem dibangun dalam **empat skala waktu** yang saling melengkapi, hasil gabungan kedua notebook:

| Skala | Horizon | Kegunaan | Notebook Sumber |
|---|---|---|---|
| **Granular** | 5, 10, 15, 20, 25, 30 menit | Kontrol otomasi real-time (kapan menyalakan sprayer/fan) | `Forecast_Model1` |
| **Jam-an (hourly)** | 1, 3, 6 jam | Early warning, operator siap-siap sebelum kondisi kritis | `Forecast_Model1` (+ CatBoost untuk CO2 +6 jam) |
| **Harian pendek** | 1, 3 hari | Perencanaan operasional jangka pendek | `Forecast_Model1` |
| **Harian panjang** | 7, 30 hari | Perencanaan jangka panjang | `Forecast_Model2` |

Setiap horizon dilatih sebagai model **terpisah** (pendekatan *direct*, bukan *recursive*), untuk menghindari akumulasi error yang membesar seiring bertambahnya langkah prediksi.

## Data

- Sumber: `data-1785322750352.csv`, 273.453 baris data sensor dari 9 perangkat ESP32, 3 klien (Bara Alam Sejahtera, Jamur Restu Bunda, Subur Makmur Baru), interval kirim data 5 menit.
- Kolom utama: `id`, `device_id`, `temperature`, `humidity`, `carbondioxide`, `recorded_at`, `created_at`.
- Kolom `id` dan `created_at` dihapus saat preprocessing (identifier & timestamp database yang tidak dipakai analisis time series); seluruh proses memakai `recorded_at`.
- Rentang riwayat berbeda per klien, penting untuk keterbatasan model horizon panjang:

| Klien | Kumbung | Rentang Riwayat |
|---|---|---|
| Jamur Restu Bunda | 4 | ± 174 hari |
| Bara Alam Sejahtera | 2 | ± 79–80 hari |
| Subur Makmur Baru | 3 | ± 31–33 hari |

## Metodologi

1. **Data cleaning & gap handling**
   - Reindex ke grid 5 menit penuh per device.
   - Gap < 30 menit diisi interpolasi linear; gap > 30 menit dibuang (bukan ditebak).
   - Kolom `is_interpolated` ditambahkan (`Forecast_Model1`) untuk membedakan data asli vs hasil tebakan, sehingga evaluasi model tidak "dicemari" data palsu.
   - Gap ±65 menit pada **27 Juli 2026** ditemukan terjadi **bersamaan di seluruh 9 device** → dikonfirmasi sebagai **gangguan server**, bukan sensor rusak. Fungsi `detect_device_offline()` ditambahkan sebagai alert operasional terpisah dari alert kondisi lingkungan.
   - `Forecast_Model2.ipynb` mengategorikan gap ke 4 tingkat (normal/kecil/sedang/besar) dan memvisualisasikannya per device sebagai bagian dari kualitas data.

2. **Feature engineering** (kedua notebook memakai pendekatan serupa, dengan variasi detail)
   - Lag features (menit/jam/hari sebelumnya), rolling mean/std, fitur waktu siklikal (`sin`/`cos` untuk jam & hari).
   - `Forecast_Model1` menambahkan: fitur lokasi/device (one-hot), rate of change.
   - `Forecast_Model2` menghasilkan target otomatis via shift untuk seluruh horizon sekaligus (`temperature_target_15m` hingga `temperature_target_30hari`, dst).

3. **Model & baseline**
   - `Forecast_Model1.ipynb`: Linear Regression, Random Forest, XGBoost, XGBoost Tuned (Optuna), LightGBM, LSTM, perbandingan penuh pada horizon 15 & 30 menit, model produksi XGBoost pada horizon lainnya.
   - `Forecast_Model2.ipynb`: CatBoost (tuning Optuna), dipakai konsisten di seluruh horizon 5 menit hingga 30 hari.
   - Kedua notebook selalu dibandingkan terhadap **baseline naive persistence** (prediksi = nilai saat ini), seluruh model ML pada seluruh horizon dan parameter terbukti mengungguli baseline ini, termasuk metrik **Skill Score vs Naive Forecast** yang dihitung eksplisit di `Forecast_Model2`.

4. **Confidence interval**
   - Quantile regression (`Forecast_Model1`) menghasilkan rentang kemungkinan, bukan cuma angka tunggal, tervalidasi lewat pengecekan *coverage*.

5. **Threshold produksi**
   - Awalnya dicoba kalibrasi otomatis dari persentil data historis per device.
   - Setelah dikonfirmasi ke dashboard produksi: threshold ternyata **dikonfigurasi manual oleh admin, sama untuk semua device**. Kode disesuaikan agar merefleksikan kondisi nyata ini; kalibrasi statistik lama disimpan sebagai referensi diskusi saja.

6. **Feature importance**
   - Grafik `gain` XGBoost timpang ekstrem ke fitur suhu saat ini (~99%), sesuai ekspektasi karena autokorelasi tinggi di horizon pendek, dikonfirmasi lewat `weight`/`cover` importance, permutation importance, dan ablation test.

## Sistem Alert

`Forecast_Model2.ipynb` membangun lapisan klasifikasi status di atas hasil forecasting, bukan cuma memprediksi angka, tapi langsung menerjemahkannya jadi status yang actionable:

- Status: **AMAN**, **WASPADA**, **BAHAYA**, dihitung baik untuk nilai sensor saat ini maupun untuk seluruh hasil forecasting di tiap horizon.
- Fungsi backend `predict_status_multi_horizon(...)` mengembalikan JSON berisi: device, timestamp, nilai sensor saat ini, status saat ini, prediksi tiap horizon, dan status prediksi tiap horizon, siap dipanggil langsung dari REST API atau dashboard.
- Ini melengkapi (bukan menggantikan) fungsi `predict_next()` / `predict_hourly()` / `predict_daily()` di `Forecast_Model1.ipynb`, yang fokus ke angka prediksi + confidence interval untuk horizon pendek-menengah.

## Evaluasi Model

Setiap model dievaluasi memakai 4 metrik: **RMSE**, **MAE**, **R²**, dan **MAPE**, ditambah **Skill Score vs Naive Forecast** pada `Forecast_Model2`. MAPE dipakai khusus untuk membandingkan performa secara adil **lintas parameter berbeda skala**, karena RMSE mentah tidak bisa dibandingkan langsung antara suhu (skala puluhan °C) dan CO2 (skala ratusan-ribuan ppm).

**Breakdown performa per kumbung/perusahaan** disediakan di setiap skala pada `Forecast_Model1.ipynb`, dalam bentuk tabel dan heatmap RMSE + MAPE per lokasi, supaya performa antar klien bisa dibandingkan langsung, bukan hanya angka gabungan semua device.

Untuk menjamin akurasi angka yang disajikan, seluruh metrik dari `Forecast_Model1` telah diverifikasi ulang terhadap berkas CSV hasil ekspor otomatis (`model_metrics_summary.csv`, `granular_model_metrics.csv`, `hourly_model_metrics.csv`, `daily_model_metrics.csv`), bukan hanya dibaca dari tampilan grafik. Untuk `Forecast_Model2`, karena belum ada CSV metrik terpisah pada saat verifikasi, angka diambil dari tabel evaluasi yang tercetak langsung di notebook (lihat [Roadmap](#roadmap) untuk rencana perbaikan ini).

## Tabel Evaluasi Gabungan Lengkap

Tabel lengkap per horizon dan parameter, termasuk model, RMSE, MAE, MAPE, dan R², tersedia di tiga tabel pada bagian [Rekomendasi Model Final](#rekomendasi-model-final-dipakai-di-web) di atas. Tabel tersebut disusun dengan prinsip **union**: untuk horizon yang tersedia di kedua notebook, dipilih model dengan RMSE terendah; untuk horizon yang hanya tersedia di satu notebook (+7 hari, +30 hari), hasil dari notebook tersebut dipakai apa adanya dengan keterangan sumber yang jelas.

## Perbandingan Lengkap 6 Algoritma (Horizon 15 & 30 Menit)

Pada horizon 15 dan 30 menit, seluruh 6 algoritma di `Forecast_Model1.ipynb` diuji pada kondisi data dan split yang identik, sehingga perbandingannya setara secara statistik. Baris tebal menandakan model terbaik.

| Parameter | Horizon | Model | RMSE | MAE | R² | MAPE |
|---|---|---|---|---|---|---|
| Temperature | 15m | Naive Persistence | 0.1824 | 0.1179 | 0.9875 | 0.49% |
| Temperature | 15m | Linear Regression | 0.1519 | 0.1064 | 0.9913 | 0.45% |
| Temperature | 15m | Random Forest | 0.0920 | 0.0712 | 0.9968 | 0.30% |
| Temperature | 15m | LightGBM | 0.0878 | 0.0682 | 0.9971 | 0.29% |
| Temperature | 15m | XGBoost | 0.0874 | 0.0680 | 0.9971 | 0.28% |
| Temperature | 15m | **XGBoost Tuned** | **0.0871** | **0.0676** | **0.9972** | **0.28%** |
| Temperature | 30m | Naive Persistence | 0.3030 | 0.1941 | 0.9656 | 0.81% |
| Temperature | 30m | Linear Regression | 0.2354 | 0.1638 | 0.9792 | 0.69% |
| Temperature | 30m | LSTM | 0.2398 | 0.1345 | 0.9785 | 0.54% |
| Temperature | 30m | Random Forest | 0.1072 | 0.0816 | 0.9957 | 0.34% |
| Temperature | 30m | LightGBM | 0.1050 | 0.0799 | 0.9959 | 0.33% |
| Temperature | 30m | **XGBoost** | **0.1041** | **0.0792** | **0.9959** | **0.33%** |
| Humidity | 15m | Naive Persistence | 0.8116 | 0.6565 | 0.8201 | 0.77% |
| Humidity | 15m | Linear Regression | 0.6733 | 0.5506 | 0.8762 | 0.65% |
| Humidity | 15m | Random Forest | 0.6361 | 0.5240 | 0.8895 | 0.62% |
| Humidity | 15m | XGBoost | 0.6349 | 0.5230 | 0.8899 | 0.61% |
| Humidity | 15m | **LightGBM** | **0.6344** | **0.5225** | **0.8901** | **0.61%** |
| Humidity | 30m | Naive Persistence | 0.8790 | 0.7088 | 0.7888 | 0.83% |
| Humidity | 30m | Linear Regression | 0.7012 | 0.5708 | 0.8656 | 0.67% |
| Humidity | 30m | Random Forest | 0.6498 | 0.5330 | 0.8846 | 0.63% |
| Humidity | 30m | LightGBM | 0.6484 | 0.5320 | 0.8851 | 0.63% |
| Humidity | 30m | **XGBoost** | **0.6484** | **0.5319** | **0.8851** | **0.63%** |
| Carbondioxide | 15m | Naive Persistence | 14.655 | 11.834 | 0.9646 | 1.66% |
| Carbondioxide | 15m | Random Forest | 12.737 | 10.369 | 0.9732 | 1.46% |
| Carbondioxide | 15m | XGBoost | 12.736 | 10.369 | 0.9732 | 1.46% |
| Carbondioxide | 15m | Linear Regression | 12.728 | 10.366 | 0.9733 | 1.46% |
| Carbondioxide | 15m | **LightGBM** | **12.724** | **10.360** | **0.9733** | **1.46%** |
| Carbondioxide | 30m | Naive Persistence | 18.063 | 14.531 | 0.9462 | 2.04% |
| Carbondioxide | 30m | Linear Regression | 14.294 | 11.596 | 0.9663 | 1.63% |
| Carbondioxide | 30m | XGBoost | 14.291 | 11.596 | 0.9663 | 1.63% |
| Carbondioxide | 30m | Random Forest | 14.286 | 11.587 | 0.9663 | 1.63% |
| Carbondioxide | 30m | **LightGBM** | **14.286** | **11.588** | **0.9663** | **1.63%** |

## Insight Kunci dari Laporan Evaluasi

1. **Model tree-based konsisten unggul, deep learning tidak diperlukan untuk horizon pendek.** Pada temperature +30 menit, LSTM menghasilkan RMSE 0.240 (R² 0.979), sedangkan XGBoost hanya 0.104 (R² 0.996), hampir setengah kesalahan LSTM, dengan waktu inferensi jauh lebih ringan. Untuk forecasting real-time yang dipanggil tiap 5 menit, kompleksitas deep learning tidak sepadan dengan biaya komputasinya.

2. **Pemilihan algoritma paling berpengaruh pada temperature, kurang berpengaruh pada humidity/CO2.** Pada temperature +15 menit, RMSE XGBoost Tuned (0.087) sekitar 40% lebih rendah dibanding CatBoost (0.144). Sebaliknya pada humidity dan CO2, selisih antar algoritma umumnya di bawah 2% pada horizon yang sama, mengindikasikan bahwa untuk temperature, pemilihan algoritma adalah faktor penentu utama, sedangkan untuk humidity/CO2, kualitas feature engineering (lag & rolling statistics) jauh lebih menentukan.

3. **Skala RMSE tidak bisa dibandingkan langsung antar parameter**, lihat [Catatan Khusus: Reliabilitas CO2](#catatan-khusus-reliabilitas-co2) untuk penjelasan lengkap.

4. **Degradasi akurasi seiring horizon memanjang bersifat wajar dan bertahap**, tanpa lonjakan tiba-tiba. RMSE temperature granular naik dari 0.058 (+5 menit) ke 0.104 (+30 menit), kenaikan konsisten dan bisa diprediksi. Pola ini mengonfirmasi model mempelajari pola temporal nyata, bukan overfitting kebetulan pada satu titik waktu.

5. **Anomali kecil di CO2 +6 jam.** Satu-satunya titik data di mana CatBoost (RMSE 10.257) tercatat sedikit lebih baik dibanding XGBoost (RMSE 10.344), selisih ~0.8%. Meski kecil, ini konsisten dengan pola umum bahwa gap antar algoritma menyempit atau bahkan berbalik arah seiring horizon memanjang, karena sinyal jangka pendek yang jadi keunggulan gradient boosting yang dituning ketat mulai berkurang relevansinya.

6. **Horizon +30 hari belum layak untuk pengambilan keputusan operasional.** R² negatif di ketiga parameter (temperature -0.112, humidity -0.110, carbondioxide -1.861), secara statistik berarti model di horizon ini berkinerja lebih buruk dibanding sekadar menebak nilai rata-rata data uji. Akar penyebabnya: sampel uji sangat sedikit (~20 data) akibat riwayat Subur Makmur Baru yang baru 32-33 hari saat notebook dijalankan.

7. **Seluruh model machine learning mengungguli baseline naive persistence**, di semua horizon dan parameter. Contoh CO2 +1 hari: baseline RMSE 3.700, XGBoost 2.922, perbaikan ~21%. Ini membuktikan fitur lag, rolling statistics, dan encoding waktu siklikal memberi nilai tambah nyata, bukan sekadar R² tinggi akibat autokorelasi data time series.

## Catatan Khusus: Reliabilitas CO2

RMSE CO2 secara mentah terlihat jauh lebih besar dibanding suhu/kelembapan (kisaran 9-14 ppm vs 0.06-0.14 °C). Ini **wajar dan tidak berarti model CO2 buruk**, penyebabnya murni skala satuan yang berbeda jauh (CO2 berkisar ratusan-ribuan ppm, temperature berkisar 18-30 °C, threshold produksi CO2 berada di 500-1500 ppm). Metrik yang adil untuk perbandingan lintas parameter adalah **MAPE**: pada horizon +15 menit, MAPE CO2 tercatat 1.46%, hanya sedikit lebih tinggi dibanding MAPE temperature 0.28%, keduanya tergolong sangat rendah, dan model CO2 sebenarnya cukup reliabel secara relatif.

Meski begitu, error absolut CO2 (~9-14 ppm) tetap perlu diwaspadai **khususnya di sekitar batas threshold** (500 / 1000 / 1500 ppm), karena selisih kecil di situ bisa mengubah klasifikasi status. Rekomendasi:

- Jangan jadikan prediksi CO2 satu-satunya pemicu aksi otomatis penuh tanpa buffer/margin.
- Tambahkan hysteresis/margin ekstra di sekitar threshold CO2 saat dipakai untuk otomasi.
- Untuk keputusan dekat batas kritis berdasarkan CO2, tetap sertakan human oversight/konfirmasi operator.

## Kapan Pakai Notebook / Model yang Mana

Panduan singkat untuk tim backend/web saat mengintegrasikan:

| Kebutuhan | Pakai |
|---|---|
| Kontrol otomasi real-time (sprayer/fan) | `Forecast_Model1`, horizon 5-30 menit |
| Early warning beberapa jam ke depan | `Forecast_Model1`, horizon 1/3/6 jam (CatBoost jadi alternatif setara khusus CO2 +6 jam) |
| Perencanaan operasional 1-3 hari | `Forecast_Model1`, horizon 1/3 hari |
| Perencanaan jangka panjang (mingguan/bulanan) | `Forecast_Model2`, horizon 7/30 hari (dengan catatan keterbatasan +30 hari) |
| Status alert siap pakai (AMAN/WASPADA/BAHAYA) tanpa hitung threshold manual | `Forecast_Model2`, `predict_status_multi_horizon()` |
| Confidence interval / rentang ketidakpastian prediksi | `Forecast_Model1`, quantile regression |
| Breakdown performa per kumbung/klien | `Forecast_Model1` |
| Retraining otomatis berkala | `Forecast_Model1`, `retrain_all()` (granular/jam/harian pendek); horizon 7/30 hari masih manual mengikuti pipeline `Forecast_Model2` |

## Dashboard

Sebagai langkah antara sebelum integrasi ke web produksi (rencana: Next.js di Vercel), tersedia **dashboard prototipe berbasis Streamlit** (`app.py`) untuk uji coba visualisasi cepat, menampilkan tren sensor, hasil forecast per horizon, dan status alert per kumbung/perusahaan. Dashboard ini bersifat sementara, dipakai untuk validasi tampilan sebelum dibangun ulang di web final.

Selain itu tersedia **dashboard web Fungi-Sense** (`forecast_api/static/dashboard.html`) yang disajikan langsung oleh API dan membaca data live dari API (kondisi aktual, forecast, rekomendasi otomasi, progres dataset). Cara menjalankannya ada di [Simulasi lokal](#simulasi-lokal-api--dashboard-fungi-sense-localhost).

`Forecast_Model2.ipynb` juga menghasilkan dashboard ringkas lintas perusahaan (perusahaan, device, parameter, horizon, nilai prediksi) sebagai bagian dari output notebook, melengkapi visualisasi di atas.

## Struktur Proyek

```
.
├── Forecast_Model1.ipynb                    # Notebook XGBoost dkk (5 menit-3 hari)
├── Forecast_Model2.ipynb                    # Notebook Nadia (CatBoost, 5 menit-30 hari + alert)
├── app.py                                   # Dashboard prototipe Streamlit
├── forecast_api/                            # API forecast (FastAPI) + dashboard Fungi-Sense
│   ├── main.py                              # Endpoint & scheduler forecast
│   ├── config.py                            # Device, horizon, threshold default, model terpilih
│   ├── features.py                          # Feature engineering (sama dengan training)
│   ├── registry.py                          # Koleksi model per parameter & horizon
│   ├── engine.py / db.py                    # Hitung forecast, simpan ke SQLite
│   └── static/dashboard.html                # Dashboard web yang membaca API
├── replay.py                                # Simulator data IoT (putar ulang CSV tiap 5 menit)
├── train_models.py                          # Training ringkas untuk simulasi (tanpa notebook)
├── train_metrics.csv                        # Metrik hasil train_models.py
├── fungisense.db                            # Database SQLite simulasi (dibuat otomatis)
├── data-1785322750352.csv                   # Data sensor mentah (snapshot, 273.453 baris)
├── configured_thresholds.json               # Threshold produksi aktif (konfigurasi manual)
├── contoh_response_api.json                 # Contoh format output prediksi (kontrak API)
├── feature_columns_*.json                   # Daftar fitur per skala model
├── granular_model_metrics.csv               # Metrik model granular (RMSE/MAE/R2/MAPE)
├── hourly_model_metrics.csv                 # Metrik model jam-an
├── daily_model_metrics.csv                  # Metrik model harian
├── model_metrics_summary.csv                # Ringkasan metrik seluruh model & horizon
├── performa_per_lokasi_*.csv                # Breakdown performa per kumbung, semua skala
├── device_offline_events.csv                # Riwayat periode device offline
├── preprocessing_gap_report.csv             # Ringkasan penanganan gap data per device
├── *.png                                    # Grafik EDA, evaluasi, heatmap per lokasi
├── models/                                  # Model dari Forecast_Model1.ipynb
│   ├── latest/                              # Salinan model PALING BARU (dipakai backend)
│   │   ├── production_{param}_{horizon}.pkl
│   │   └── version_info.json
│   └── {YYYYMMDD_HHMMSS}/                    # Arsip versi model (untuk rollback)
└── model_tersimpan/                         # Model dari Forecast_Model2.ipynb
    ├── nowcast/                             # 5-30 menit
    ├── jam/                                 # 1/3/6 jam
    └── harian/                              # 1/3/7/30 hari
        ├── {param}_{horizon}_catboost.pkl
        └── feature_cols.json
```

`{param}` = `temperature` / `humidity` / `carbondioxide`. `{horizon}` di `models/latest/` = `5m`…`30m` (granular), `1h`/`3h`/`6h` (jam), `1d`/`3d` (harian); di `model_tersimpan/` = `5m`…`30m`, `1jam`/`3jam`/`6jam`, `1hari`/`3hari`/`7hari`/`30hari`.

## Cara Menjalankan

**`Forecast_Model1.ipynb`:**
1. Buka di Google Colab (direkomendasikan untuk LSTM) atau Jupyter/VS Code lokal.
2. Siapkan file data CSV sensor sesuai `DATA_FILENAME`.
3. **Runtime > Run all**. ZIP artefak lengkap otomatis ter-download di sel paling akhir.

**`Forecast_Model2.ipynb` (Nadia):**
1. Pastikan library terpasang: `pandas`, `numpy`, `matplotlib`, `seaborn`, `catboost`, `optuna`, `scikit-learn`.
2. Jalankan seluruh sel secara berurutan mulai dari data loading hingga bagian penyimpanan model.

**Dashboard prototipe:**
```bash
streamlit run app.py
```

### Simulasi lokal: API + Dashboard Fungi-Sense (localhost)

Simulasi sistem lengkap di satu laptop: `replay.py` memutar ulang CSV seolah 9 device mengirim data tiap 5 menit, API menghitung forecast secara berkala, dan dashboard menampilkan hasilnya.

```
replay.py ──POST /ingest──► API (FastAPI + SQLite) ──scheduler──► forecast tersimpan
                                    ▲
                 dashboard ──GET /status, /forecast, /history, /dataset
```

Semua perintah dijalankan dari folder `Forecast_Jamur/`.

**1. Install library (sekali saja)**
```bash
pip install -r forecast_api/requirements.txt
```

**2. Siapkan model (sekali saja, atau setiap ingin training ulang)**

Pilih salah satu:
- **Training cepat lokal** (sekitar 30 detik, hanya XGBoost + CatBoost tanpa tuning):
  ```bash
  python3 train_models.py --csv data-1785322750352.csv
  ```
- **Hasil notebook**: taruh `models/latest/`, `feature_columns_*.json`, `configured_thresholds.json` (dari `Forecast_Model1`) dan `model_tersimpan/` (dari `Forecast_Model2`) di folder ini.

Keduanya menghasilkan file berikut, yang dibaca API:

| File | Fungsi |
|---|---|
| `models/latest/production_*.pkl` | Model XGBoost/LightGBM per parameter & horizon |
| `model_tersimpan/{jam,harian}/*_catboost.pkl` | Model CatBoost (CO2 +6 jam, semua +7 hari) |
| `feature_columns_{granular,hourly,daily}.json` | Daftar & urutan kolom input yang diharapkan model; harus sama persis dengan saat training |
| `configured_thresholds.json` | Batas Normal/Peringatan/Kritis per parameter & device (default: tabel Skema ProSada) |

**3. Terminal 1: jalankan API + dashboard**
```bash
GBM_DIR=. CATBOOST_DIR=model_tersimpan FORECAST_INTERVAL_SEC=5 \
  python3 -m uvicorn forecast_api.main:app --port 8000
```
`FORECAST_INTERVAL_SEC=5` membuat forecast dihitung ulang tiap 5 detik supaya mengikuti replay yang dipercepat. Untuk kecepatan asli, hapus variabel ini (default 300 detik).

**4. Terminal 2: jalankan simulasi data masuk**
```bash
python3 replay.py --csv data-1785322750352.csv --interval 2
```
- Diawali *warm-up*: riwayat ±22 hari dikirim sekaligus supaya fitur lag jam/hari terisi, lalu data dikirim per tick 5 menit.
- `--interval 2` = 1 tick tiap 2 detik (dipercepat). `--interval 300` = real-time.
- Opsi lain: `--devices 1 4` (hanya device tertentu), `--max-ticks 100`, `--start "2026-07-20 15:00" --no-warmup` (lanjut dari waktu tertentu tanpa mengirim ulang riwayat).

**5. Buka di browser**

| URL | Isi |
|---|---|
| `http://localhost:8000` | Dashboard Fungi-Sense (refresh otomatis tiap 5 detik) |
| `http://localhost:8000/docs` | Dokumentasi & uji coba seluruh endpoint |
| `http://localhost:8000/models` | Cek model termuat (`missing` harus kosong) |
| `http://localhost:8000/health` | Status API & waktu forecast terakhir |

Endpoint utama:

| Endpoint | Fungsi |
|---|---|
| `POST /ingest` | Terima data sensor (satu reading atau batch), format sama untuk ESP32 maupun replay |
| `GET /status` | Kondisi aktual terakhir + status + rekomendasi tindakan |
| `GET /forecast` | Forecast terbaru (filter `device_id`, `param`, `horizon`) |
| `GET /alerts` | Forecast yang masuk Peringatan/Kritis |
| `GET /actions` | Rekomendasi Exhaust Fan & Water Sprayer per kumbung (aktual + forecast ≤ 30 menit), hanya rekomendasi |
| `GET /history` | Data aktual untuk grafik |
| `GET /dataset` | Progres pengumpulan data per device |
| `POST /chat` | Tanya-jawab Fungi-Sense Assistant (butuh `NVIDIA_API_KEY` di `.env`) |
| `GET /monitoring` | Catatan perkembangan otomatis (ringkasan harian & kejadian), sumber retrieval asisten |
| `GET /knowledge?q=` | Cari potongan knowledge base (PDF budidaya + dokumen kalibrasi) |
| `POST /knowledge/rebuild` | Ingest ulang semua file di `knowledge/` setelah menambah/mengganti dokumen |
| `GET /calibration` | Kalibrasi panduan budidaya jamur tiram × threshold & data dashboard |
| `POST /monitoring/rebuild` | Bangun ulang semua catatan perkembangan |
| `POST /models/reload` | Muat ulang model setelah file model diganti, tanpa restart |
| `POST /forecast/run` | Paksa hitung forecast sekarang |

**6. (Opsional) Aktifkan Fungi-Sense Assistant**

Panel "Tanya Fungi-Sense Assistant" di dashboard memakai LLM dari NVIDIA NIM dan menjawab dari data live (`/status`, `/forecast`, `/actions`) serta **catatan perkembangan** yang dibuat otomatis dari data dashboard (`/monitoring`, juga tampil di panel "Catatan perkembangan"). Rancangan lengkap RAG ada di [`SKEMA_RAG.md`](SKEMA_RAG.md); yang sudah dibuat adalah tahap 1 (data live, belum ada retrieval dokumen).

1. Ambil API key di [build.nvidia.com](https://build.nvidia.com) (bentuk `nvapi-...`).
2. Isi `NVIDIA_API_KEY` dan `NVIDIA_CHAT_MODEL` di file `.env` (template: `.env.example`). Pilih model chat yang mendukung tool calling.
3. Tidak perlu restart API; `.env` dibaca ulang setiap pertanyaan. Cek `GET /health` → `"assistant_ready": true`.

**Knowledge base:** taruh dokumen PDF/Markdown di folder `knowledge/`, lalu jalankan `curl -X POST localhost:8000/knowledge/rebuild` (atau restart API). Saat ini berisi `budidaya-jamur-tiram.pdf` dan `kalibrasi_pdf_dashboard.md` (dibuat otomatis: perbandingan panduan PDF dengan threshold & data dashboard, juga tampil di halaman Evaluasi). Threshold dashboard tidak diubah oleh kalibrasi; panduan PDF dipakai sebagai target optimal (mis. suhu optimal 25–26°C di dalam rentang Normal 22–28°C).

**Catatan**
- Data simulasi tersimpan di `fungisense.db`. Hapus file ini (saat API mati) untuk mulai dari kosong.
- Setelah mengganti file model, jalankan `curl -X POST localhost:8000/models/reload`.
- API harus dijalankan dengan **1 worker** (default uvicorn), karena scheduler forecast berjalan di dalam proses API.
- Hentikan API/replay dengan `Ctrl+C` di masing-masing terminal.

## Model Versioning & Retraining

Model dari `Forecast_Model1.ipynb` disimpan **dua kali** setiap kali dilatih atau di-retrain:

- **`models/{timestamp}/`**, arsip versi bertimestamp, untuk riwayat dan rollback bila model baru ternyata lebih buruk.
- **`models/latest/`**, selalu berisi salinan model paling baru; ini yang sebaiknya dipakai backend/web secara default.

`retrain_all(new_raw_df)` menjalankan ulang pipeline lengkap untuk **ketiga skala sekaligus** (granular, jam, harian pendek) dari satu pemanggilan fungsi, dilengkapi `align_columns()` untuk menjamin konsistensi kolom fitur meski data retraining tidak mencakup semua lokasi. Model CatBoost horizon 7/30 hari saat ini disimpan lokal tanpa mekanisme versioning otomatis, lihat [Roadmap](#roadmap).

## Output / Artefak

| Artefak | Sumber | Fungsi |
|---|---|---|
| `production_{param}_{horizon}.pkl` | `Forecast_Model1` | Model prediksi XGBoost/LightGBM per parameter & horizon |
| `{horizon}_catboost.pkl` | `Forecast_Model2` | Model CatBoost, termasuk horizon 7 & 30 hari |
| `production_temperature_15m_quantile_*.pkl` | `Forecast_Model1` | Model quantile untuk confidence interval |
| `configured_thresholds.json` | `Forecast_Model1` | Threshold aktif sistem (konfigurasi manual) |
| `feature_columns_*.json` | `Forecast_Model1` | Kontrak data fitur untuk tim backend |
| `*_model_metrics.csv` | `Forecast_Model1` | Laporan akurasi (RMSE, MAE, R², MAPE) tiap model |
| `performa_per_lokasi_*.csv` | `Forecast_Model1` | Breakdown akurasi per kumbung/perusahaan |
| `device_offline_events.csv` | `Forecast_Model1` | Riwayat periode device offline |
| `contoh_response_api.json` | `Forecast_Model1` | Kontrak API, contoh output prediksi |
| `predict_status_multi_horizon(...)` | `Forecast_Model2` | Fungsi backend, output JSON status alert multi-horizon |

## Keterbatasan

- **Horizon +30 hari tidak layak dipakai untuk keputusan operasional**, R² negatif di ketiga parameter (temperature -0.112, humidity -0.110, carbondioxide -1.861), akibat sampel uji Subur Makmur Baru yang masih sangat terbatas (~20 data uji).
- Model harian untuk **Subur Makmur Baru** secara umum dilatih dengan sampel jauh lebih sedikit (riwayat ±33 hari), hasil dianggap sementara/kurang stabil hingga data historis bertambah minimal 60-90 hari.
- Threshold saat ini statis per parameter (bukan per fase pertumbuhan/varietas).
- Prediksi CO2 punya error absolut lebih terasa di sekitar batas threshold dibanding suhu/kelembapan.
- Model belum bisa generalize ke lokasi/klien baru di luar 3 klien yang sudah ada (fitur lokasi bersifat one-hot spesifik terhadap 3 klien saat ini).
- Kedua notebook memakai skema split data dengan rasio berdekatan namun berbeda (80/20 per device pada `Forecast_Model2` vs 85/15 berbasis waktu pada `Forecast_Model1`), tergolong minor dan tidak mengubah validitas perbandingan, namun perlu diketahui saat membaca hasil gabungan.
- Berkas metrik CSV untuk `Forecast_Model2` belum tersedia terpisah dari notebook pada saat verifikasi laporan evaluasi, lihat [Roadmap](#roadmap).

## Roadmap

- [ ] Integrasi model dari `models/latest/` (XGBoost/LightGBM) dan `model_tersimpan/` (CatBoost 7/30 hari) ke satu service backend web yang sama; pindahkan `CONFIGURED_THRESHOLDS` ke database.
- [ ] Bangun web produksi (Next.js/Vercel) menggantikan dashboard prototipe Streamlit, memanggil kombinasi model dari kedua notebook sesuai [panduan horizon](#kapan-pakai-notebook--model-yang-mana).
- [ ] Satukan `predict_next()`/`predict_hourly()`/`predict_daily()` dan `predict_status_multi_horizon()` menjadi satu kontrak API yang konsisten untuk seluruh horizon (5 menit-30 hari).
- [ ] Jadwalkan `retrain_all()` secara berkala (server/cron); bangun mekanisme retraining & versioning otomatis serupa untuk model CatBoost horizon 7/30 hari.
- [ ] Evaluasi ulang horizon +30 hari setelah riwayat data seluruh klien (khususnya Subur Makmur Baru) mencapai minimal 60-90 hari.
- [ ] Simpan metrik CatBoost sebagai CSV terstruktur (belum tersedia saat ini) agar audit angka di eksperimen berikutnya tidak bergantung pada pembacaan ulang notebook.
- [ ] Diskusi dengan tim agronomis soal margin/buffer tambahan pada threshold CO2 untuk otomasi.
- [ ] Integrasi web dengan sumber data live (spreadsheet/API) untuk simulasi real-time.

## Referensi

- **Laporan Evaluasi Model** (PDF), perbandingan dan konsolidasi lengkap hasil kedua notebook, termasuk tabel evaluasi gabungan per parameter, analisis insight, dan rekomendasi model final per horizon. Menjadi rujukan utama seluruh angka pada README ini.
- **Dokumen Pemilihan Model untuk Web** (Google Docs), [https://docs.google.com/document/d/1gGwN2zyRp9OGB7iQIBDfD0cQfcCRKSnlr68gOO777wY/edit](https://docs.google.com/document/d/1gGwN2zyRp9OGB7iQIBDfD0cQfcCRKSnlr68gOO777wY/edit)

---

*Dikembangkan oleh tim Greenhouse Monitoring Fungi-Sense: **Alisha**, **Nadia Nafista**, **Dayinta**, dan **Nurin**, bekerja sama dengan pendekatan independen yang saling melengkapi untuk menghasilkan sistem forecasting yang lebih lengkap dan teruji dibanding hasil satu jalur eksperimen saja.*