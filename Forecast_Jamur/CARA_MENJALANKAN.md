# Cara Menjalankan dan Mematikan Fungi-Sense

Catatan singkat untuk menjalankan dashboard, simulasi data sensor, dan chatbot di laptop (localhost). Semua perintah dijalankan dari folder `Forecast_Jamur/`.

## Sekali saja: persiapan

```bash
cd Forecast_Jamur
pip install -r forecast_api/requirements.txt
```

Model (`models/latest/`, `model_tersimpan/`) dan database simulasi (`fungisense.db`) sudah ada di repo, jadi tidak perlu training.

Untuk chatbot, buat file `.env` di folder `Forecast_Jamur/` (file ini tidak ikut di repo):

```bash
NVIDIA_API_KEY=nvapi-isi-key-kamu
NVIDIA_CHAT_MODEL=nvidia/nemotron-3.5-lightning-30b-a3b
ASSISTANT_DISABLE_THINKING=true
```

API key diambil dari [build.nvidia.com](https://build.nvidia.com) (login, buka halaman model, klik **Get API Key**). Tanpa `.env`, dashboard tetap jalan; hanya chatbot yang tidak aktif.

## Menjalankan

### 1. Nyalakan server (Terminal 1)

```bash
cd Forecast_Jamur
GBM_DIR=. CATBOOST_DIR=model_tersimpan FORECAST_INTERVAL_SEC=5 python3 -m uvicorn forecast_api.main:app --port 8000
```

Tunggu sampai muncul `Uvicorn running on http://127.0.0.1:8000`, lalu buka **http://localhost:8000** di browser.

Sampai di sini dashboard sudah bisa dipakai dengan data yang tersimpan di `fungisense.db`, tetapi angkanya belum bergerak.

### 2. Jalankan simulasi data masuk (Terminal 2, opsional)

Buka tab terminal baru, lalu:

```bash
cd Forecast_Jamur
python3 replay.py --csv data-1785322750352.csv --interval 2 --start "2026-07-22 22:25" --no-warmup
```

Ini melanjutkan simulasi dari data terakhir di database (22 Juli 2026, 22.20). Setiap 2 detik dikirim satu data per 5 menit simulasi, dan dashboard ikut bergerak. Simulasi selesai sendiri saat data habis (29 Juli 2026).

`--interval 300` membuat kecepatannya sama dengan aslinya (satu data tiap 5 menit).

## Mematikan

1. Di Terminal 2 (replay), tekan **`Ctrl + C`**.
2. Di Terminal 1 (server), tekan **`Ctrl + C`**.

Data yang sudah masuk tetap tersimpan di `fungisense.db`.

Bila terminalnya sudah tertutup tetapi server masih jalan (port 8000 masih terpakai):

```bash
lsof -ti :8000 | xargs kill
pkill -f replay.py
```

Sebelum `git push`, pastikan server sudah mati supaya semua data tersimpan ke `fungisense.db` (bukan tertahan di file sementara `fungisense.db-wal`).

## Mengulang simulasi dari awal

1. Matikan server dan replay (lihat bagian Mematikan).
2. Hapus database: `rm fungisense.db*`
3. Nyalakan server (langkah 1), lalu jalankan replay tanpa opsi tambahan:
   ```bash
   python3 replay.py --csv data-1785322750352.csv --interval 2
   ```
   Replay mengirim riwayat awal dulu, lalu mulai dari 19 Juli 2026 (±1,5 jam sampai selesai).

## Jika ada masalah

| Gejala | Solusi |
|---|---|
| `address already in use` | Server lama masih jalan. Matikan dengan `lsof -ti :8000 \| xargs kill`, lalu nyalakan lagi. |
| Dashboard: "Server tidak terhubung" | Terminal 1 belum dijalankan atau sudah berhenti. Nyalakan lagi, lalu muat ulang halaman. |
| Angka dashboard tidak bergerak | Replay belum jalan atau datanya sudah habis. Jalankan Terminal 2, atau ulang dari awal. |
| Chatbot: "NVIDIA_API_KEY belum diisi" / "ditolak" | Isi atau perbarui key di `.env`. Tidak perlu restart server. |
| Chatbot: "Model … tidak ditemukan" | `NVIDIA_CHAT_MODEL` harus nama model, bukan API key. |
| Chatbot: batas request tercapai | Kuota gratis NVIDIA ±40 request/menit. Tunggu sebentar. |
