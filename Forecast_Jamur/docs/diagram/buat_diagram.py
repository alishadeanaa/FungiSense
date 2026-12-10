"""
Membuat 4 diagram alur Fungi-Sense (SVG 1600×900, rasio slide 16:9).
Ubah teks di bawah lalu jalankan:  python3 buat_diagram.py
"""

from xml.sax.saxutils import escape as E

INK, MUTE, LINE, BRAND, TINT, BG = "#14301f", "#4f6a5a", "#c9dccf", "#1f7a4d", "#eef7f1", "#f7fbf8"
FONT = "Instrument Sans, Helvetica Neue, Helvetica, Arial, sans-serif"


class D:
    def __init__(self, title, sub):
        self.o, self.title, self.sub = [], title, sub

    def box(self, x, y, w, h, title, lines=(), n=None, accent=False, size=15):
        fill, stroke, sw = (TINT, BRAND, 2) if accent else ("#ffffff", LINE, 1.5)
        self.o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="14" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')
        tx = x + 20
        if n is not None:
            self.o.append(f'<circle cx="{x + 30}" cy="{y + 32}" r="15" fill="{BRAND}"/>'
                          f'<text x="{x + 30}" y="{y + 37.5}" text-anchor="middle" font-size="15" font-weight="700" fill="#fff">{n}</text>')
            tx = x + 56
        self.o.append(f'<text x="{tx}" y="{y + 38}" font-size="20" font-weight="700" fill="{INK}">{E(title)}</text>')
        for i, line in enumerate(lines):
            self.o.append(f'<text x="{x + 20}" y="{y + 70 + i * (size + 7)}" font-size="{size}" fill="{MUTE}" '
                          f'xml:space="preserve">{E(line)}</text>')

    def pill(self, x, y, w, h, text):
        self.o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{h / 2}" fill="#ffffff" stroke="{BRAND}" stroke-width="1.5"/>'
                      f'<text x="{x + w / 2}" y="{y + h / 2 + 5.5}" text-anchor="middle" font-size="16" font-weight="600" '
                      f'fill="{BRAND}">{E(text)}</text>')

    def arrow(self, pts, dash=False, label=None, lpos=None):
        dash_attr = 'stroke-dasharray="6 5"' if dash else ""
        points = " ".join(f"{x},{y}" for x, y in pts)
        self.o.append(f'<polyline points="{points}" fill="none" stroke="{BRAND}" stroke-width="2.2" {dash_attr} marker-end="url(#ah)"/>')
        if label:
            self.o.append(f'<text x="{lpos[0]}" y="{lpos[1]}" font-size="14" font-style="italic" fill="{MUTE}" '
                          f'text-anchor="middle">{E(label)}</text>')

    def lane(self, x, y, w, h, label, label_x=None):
        self.o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="18" fill="none" stroke="{LINE}" stroke-width="1.5" stroke-dasharray="8 6"/>'
                      f'<text x="{label_x or x + 18}" y="{y - 10}" font-size="15" font-weight="600" fill="{MUTE}">{E(label)}</text>')

    def note(self, x, y, text, size=15, color=MUTE, weight=400):
        self.o.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}">{E(text)}</text>')

    def save(self, path):
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="900" viewBox="0 0 1600 900" font-family="{FONT}">'
               f'<defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse">'
               f'<path d="M0,0 L10,5 L0,10 z" fill="{BRAND}"/></marker></defs>'
               f'<rect width="1600" height="900" fill="{BG}"/>'
               f'<text x="60" y="66" font-size="34" font-weight="700" fill="{INK}">{E(self.title)}</text>'
               f'<text x="60" y="98" font-size="17" fill="{MUTE}">{E(self.sub)}</text>' + "".join(self.o) + "</svg>")
        with open(path, "w", encoding="utf-8") as f:
            f.write(svg)


def diagram_model():
    d = D("Dari data sensor ke model terbaik",
          "Alur pengolahan data dan pemilihan model forecasting (Forecast_Model1 & Forecast_Model2)")
    w, h, y = 335, 200, 140
    xs = [60, 440, 820, 1200]
    d.box(xs[0], y, w, h, "Data mentah", ["273.453 baris dari 9 ESP32", "3 perusahaan, 9 kumbung", "Suhu, kelembapan, CO₂",
                                          "Data tiap 5 menit", "Riwayat 31–174 hari per klien"], n=1)
    d.box(xs[1], y, w, h, "Pembersihan", ["Hapus kolom id & created_at", "Urutkan per device", "Bulatkan waktu ke grid 5 menit",
                                          "Gabungkan data duplikat", "Outlier dicatat, tidak dibuang"], n=2)
    d.box(xs[2], y, w, h, "Penanganan gap", ["Reindex ke grid 5 menit penuh", "Gap ≤ 30 menit: interpolasi",
                                             "Gap > 30 menit: dibuang", "Humidity device 1 & 4 sebelum",
                                             "7 Jun 2026 dibuang (sensor bergeser)"], n=3)
    d.box(xs[3], y, w, h, "Agregasi 3 skala", ["Granular: per 5 menit", "Per jam: rata-rata 1 jam", "Per hari: rata-rata 1 hari",
                                               "Tiap skala punya model sendiri"], n=4)
    for i in range(3):
        d.arrow([(xs[i] + w, y + h / 2), (xs[i + 1] - 6, y + h / 2)])
    w2, h2, y2 = 272, 330, 440
    xs2 = [1263, 961, 659, 357, 55]
    d.arrow([(xs[3] + w / 2, y + h), (xs[3] + w / 2, y2 - 6)])
    d.box(xs2[0], y2, w2, h2, "Fitur & target", ["Lag 5–60 mnt, 1–24 jam,", "1–14 hari", "Rolling mean & std", "Selisih 5 menit",
                                                 "Jam & hari (sin/cos)", "Lokasi (one-hot)", "Target = nilai pada horizon",
                                                 "(1 model per horizon)"], n=5)
    d.box(xs2[1], y2, w2, h2, "Split waktu", ["Data lama → latih", "Data terbaru → uji", "Model1: 85% / 15%", "Model2: 80% / 20%",
                                              "per device", "Tanpa acak (time series)"], n=6)
    d.box(xs2[2], y2, w2, h2, "Training 2 jalur", ["Model1 (5 mnt–3 hari):", "LR, Random Forest, XGBoost,",
                                                   "XGBoost Tuned (Optuna),", "LightGBM, LSTM", "", "Model2 (5 mnt–30 hari):",
                                                   "CatBoost + Optuna"], n=7)
    d.box(xs2[3], y2, w2, h2, "Evaluasi", ["RMSE, MAE, MAPE, R²", "Dibandingkan baseline naive", "(nilai sekarang = prediksi)",
                                           "Skill score vs naive", "Semua model ML", "mengalahkan baseline"], n=8)
    d.box(xs2[4], y2, w2, h2, "Model terbaik", ["RMSE terendah per", "parameter × horizon:", "XGBoost / LightGBM:",
                                                "5 mnt – 3 hari", "CatBoost: CO₂ +6 jam,", "semua +7 hari", "+30 hari tidak dipakai",
                                                "(R² negatif)"], n=9, accent=True)
    for i in range(4):
        d.arrow([(xs2[i], y2 + h2 / 2), (xs2[i + 1] + w2 + 6, y2 + h2 / 2)])
    d.note(55, 830, "Hasil disimpan: models/gbm/ (latest/*.pkl, feature_columns_*.json, configured_thresholds.json), models/catboost/")
    d.save("1_preprocessing_sampai_model.svg")


def diagram_api():
    d = D("Alur API forecast", "Hitung sekali di server, dashboard dan aktuator cukup membaca hasilnya")
    w, h = 335, 190
    r1, r2, r3 = 140, 410, 680
    xs = [60, 440, 820, 1200]
    d.box(xs[0], r1, w, h, "Data masuk", ["ESP32 di kumbung, atau", "replay.py (simulasi)", "Satu data per 5 menit"], n=1)
    d.box(xs[1], r1, w, h, "POST /ingest", ["Validasi device_id & format", "Simpan ke tabel", "sensor_readings (SQLite)",
                                            "Tandai device ada data baru"], n=2)
    d.box(xs[2], r1, w, h, "Scheduler", ["Jalan tiap 5 menit", "(5 detik saat demo)", "Hanya device yang",
                                         "menerima data baru"], n=3)
    d.box(xs[3], r1, w, h, "Siapkan data", ["Ambil riwayat 21 hari", "Grid 5 menit + interpolasi", "Agregasi per jam & hari",
                                            "(hanya periode lengkap)"], n=4)
    for i in range(3):
        d.arrow([(xs[i] + w, r1 + h / 2), (xs[i + 1] - 6, r1 + h / 2)])
    d.arrow([(xs[3] + w / 2, r1 + h), (xs[3] + w / 2, r2 - 6)])
    d.box(xs[3], r2, w, h, "Bangun fitur", ["Fungsi fitur yang sama", "dengan saat training", "Urutan kolom dari",
                                            "feature_columns_*.json"], n=5)
    d.box(xs[2], r2, w, h, "Koleksi model", ["Pilih model per", "parameter × horizon", "XGBoost/LightGBM atau CatBoost",
                                             "Cadangan bila file hilang"], n=6)
    d.box(xs[1], r2, w, h, "Prediksi & status", ["9 kumbung × 3 parameter", "× 12 horizon = 324 prediksi",
                                                 "Status Normal/Peringatan/Kritis", "(threshold Skema ProSada)"], n=7)
    d.box(xs[0], r2, w, h, "Simpan hasil", ["forecasts: hasil terbaru", "forecast_log: semua prediksi",
                                            "(untuk cek akurasi nanti)", "Rekomendasi fan & sprayer"], n=8)
    for i in (3, 2, 1):
        d.arrow([(xs[i], r2 + h / 2), (xs[i - 1] + w + 6, r2 + h / 2)])
    d.arrow([(xs[0] + w / 2, r2 + h), (xs[0] + w / 2, r3 - 6)])
    d.box(xs[0], r3, w + 380, h, "Endpoint baca", ["GET /status    kondisi terkini", "GET /forecast  hasil prediksi",
                                                   "GET /actions   saran fan & sprayer"], n=9, size=16)
    d.o.append(f'<text x="{xs[0] + 380}" y="{r3 + 70}" font-size="16" fill="{MUTE}" xml:space="preserve">GET /alerts    Peringatan/Kritis</text>'
               f'<text x="{xs[0] + 380}" y="{r3 + 93}" font-size="16" fill="{MUTE}" xml:space="preserve">GET /history   data grafik</text>'
               f'<text x="{xs[0] + 380}" y="{r3 + 116}" font-size="16" fill="{MUTE}" xml:space="preserve">GET /dataset   progres data</text>')
    d.arrow([(xs[0] + w + 380, r3 + h / 2), (xs[2] + 40 - 6, r3 + h / 2)])
    d.box(xs[2] + 40, r3, w + 340, h, "Dashboard Fungi-Sense", ["Refresh tiap 5 detik", "Grafik, tabel forecast, rekomendasi",
                                                                "aktuator, catatan perkembangan", "http://localhost:8000"],
          n=10, accent=True)
    d.save("2_alur_api.svg")


def diagram_simulasi():
    d = D("Simulasi data masuk tiap 5 menit", "replay.py memutar ulang CSV sensor seolah 9 perangkat ESP32 mengirim data")
    w, h, y = 335, 175, 150
    xs = [60, 440, 820, 1200]
    d.box(xs[0], y, w, h, "Baca CSV", ["data-1785322750352.csv", "Urutkan berdasarkan waktu", "Kelompokkan per tick 5 menit",
                                       "(1 tick = data 9 kumbung)"], n=1)
    d.box(xs[1], y, w, h, "Warm-up", ["Kirim riwayat awal sekaligus", "(±248 ribu baris, batch 5.000)",
                                      "Supaya fitur lag jam & hari", "langsung terisi"], n=2)
    d.box(xs[2], y, w, h, "Forecast awal", ["POST /forecast/run", "324 prediksi pertama", "Dashboard langsung terisi"], n=3)
    d.box(xs[3], y, w, h, "Mulai replay", ["Mulai 19 Jul 2026 22.20", "2.813 tick (±10 hari data)", "Opsi --start & --no-warmup",
                                           "untuk melanjutkan"], n=4)
    for i in range(3):
        d.arrow([(xs[i] + w, y + h / 2), (xs[i + 1] - 6, y + h / 2)])
    d.lane(60, 470, 1475, 330, "Diulang setiap tick sampai data habis", label_x=330)
    lx, lw, ly, lh = [110, 540, 970], 380, 520, 200
    d.arrow([(xs[3] + w / 2, y + h), (xs[3] + w / 2, 440), (lx[0] + lw / 2, 440), (lx[0] + lw / 2, ly - 6)])
    d.box(lx[0], ly, lw, lh, "Kirim 1 tick", ["POST /ingest berisi 9 data", "(suhu, kelembapan, CO₂", "per kumbung)",
                                              "Format sama dengan ESP32 asli"], n=5)
    d.box(lx[1], ly, lw, lh, "API memproses", ["Simpan ke sensor_readings", "Scheduler hitung forecast,",
                                               "status, rekomendasi aktuator", "Catatan perkembangan diperbarui"], n=6)
    d.box(lx[2], ly, lw, lh, "Tunggu interval", ["--interval 2: demo,", "1 jam simulasi ≈ 24 detik", "--interval 300: real-time",
                                                 "API mati: coba ulang ±1 menit"], n=7)
    d.arrow([(lx[0] + lw, ly + lh / 2), (lx[1] - 6, ly + lh / 2)])
    d.arrow([(lx[1] + lw, ly + lh / 2), (lx[2] - 6, ly + lh / 2)])
    d.arrow([(lx[2] + lw / 2, ly + lh), (lx[2] + lw / 2, ly + lh + 40), (lx[0] + lw / 2, ly + lh + 40), (lx[0] + lw / 2, ly + lh + 6)],
            label="tick berikutnya (+5 menit waktu data)", lpos=((lx[0] + lx[2] + lw) / 2, ly + lh + 32))
    d.pill(1395, 560, 120, 56, "Selesai")
    d.arrow([(lx[2] + lw, 588), (1395 - 6, 588)])
    d.note(1455, 545, "data habis", size=14)
    d.note(60, 860, "Saat perangkat ESP32 asli tersambung, replay.py cukup dimatikan; API dan dashboard tidak perlu diubah.",
           size=16, color=INK, weight=600)
    d.save("3_simulasi_5_menit.svg")


def diagram_rag():
    d = D("Alur RAG Fungi-Sense Assistant", "Chatbot menjawab dari data live, catatan perkembangan, dan panduan budidaya jamur tiram")
    d.lane(60, 140, 1480, 280, "Sumber pengetahuan (disiapkan otomatis)")
    cw, ch, cy = 335, 150, 165
    cx = [85, 450, 815, 1180]
    d.box(cx[0], cy, cw, ch, "Data live", ["Kondisi terkini, forecast,", "rekomendasi aktuator", "dari API (tiap 5 menit)"])
    d.box(cx[1], cy, cw, ch, "Catatan perkembangan", ["Dari data sensor tiap 30 detik", "Ringkasan harian per kumbung",
                                                      "Kejadian di luar rentang normal"])
    d.box(cx[2], cy, cw, ch, "Panduan budidaya", ["PDF jamur tiram (10 hal.)", "Ekstrak teks, bersihkan,",
                                                  "potong ±220 kata per bagian"])
    d.box(cx[3], cy, cw, ch, "Kalibrasi", ["Angka PDF × threshold", "& data dashboard", "Diperbarui tiap 5 menit"])
    for x, store in zip(cx, ["sensor_readings, forecasts", "monitor_docs", "knowledge_chunks", "knowledge_chunks"]):
        d.arrow([(x + cw / 2, cy + ch), (x + cw / 2, cy + ch + 22)])
        d.pill(x + 20, cy + ch + 28, cw - 40, 44, store)
    d.lane(60, 480, 1480, 370, "Saat pengguna bertanya")
    by, bh = 520, 190
    d.box(85, by, 300, bh, "Pertanyaan", ["Lewat tombol", "\"Tanya Asisten\"", "+ kumbung yang dipilih"], n=1)
    d.box(425, by, 330, bh, "POST /chat", ["Sertakan data live kumbung", "terpilih + ringkasan", "9 kumbung",
                                           "System prompt: aturan & sumber"], n=2)
    d.box(795, by, 330, bh, "LLM NVIDIA", ["Nemotron 3.5 Lightning", "Mode berpikir dimatikan", "Langkah pertama wajib",
                                           "memanggil tool"], n=3)
    d.box(1165, by, 350, bh + 120, "Tools", ["get_status: kondisi kumbung", "get_forecast: hasil prediksi",
                                             "get_actions: saran fan/sprayer", "search_monitoring: catatan",
                                             "   perkembangan (BM25)", "search_knowledge: panduan",
                                             "   PDF & kalibrasi (BM25)", "Hasil dikirim balik ke LLM"], n=4)
    d.arrow([(385, by + bh / 2), (425 - 6, by + bh / 2)])
    d.arrow([(755, by + bh / 2), (795 - 6, by + bh / 2)])
    d.arrow([(1125, by + bh / 2 - 25), (1165 - 6, by + bh / 2 - 25)])
    d.arrow([(1165, by + bh / 2 + 25), (1125 + 6, by + bh / 2 + 25)])
    for x in cx:
        d.arrow([(1340, by), (1340, 450), (x + cw / 2, 450), (x + cw / 2, cy + ch + 78)], dash=True)
    d.box(425, by + bh + 40, 700, 100, "Jawaban + sumber",
          ["Kalimat ringkas, angka dari data, sumber disebut (data live / catatan / PDF hal. N)"], n=5, accent=True)
    d.arrow([(960, by + bh), (960, by + bh + 34)])
    d.save("4_alur_rag.svg")


if __name__ == "__main__":
    diagram_model()
    diagram_api()
    diagram_simulasi()
    diagram_rag()
    print("4 diagram SVG dibuat")
