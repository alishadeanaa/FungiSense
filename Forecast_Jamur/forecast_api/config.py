"""
Konfigurasi bersama: device, parameter, horizon, threshold default, dan
peta "model terpilih" per (parameter, horizon) sesuai README (Rekomendasi
Model Final). Semua path artefak bisa dioverride lewat environment variable.
"""

import os

# --- Lokasi artefak & database (override via env) ---------------------------
# Default relatif terhadap folder Forecast_Jamur/, jadi server bisa dijalankan
# tanpa env var apa pun.
# GBM_DIR      : artefak Forecast_Model1 (XGBoost/LightGBM): latest/production_*.pkl,
#                feature_columns_*.json, configured_thresholds.json
# CATBOOST_DIR : artefak Forecast_Model2 (CatBoost): jam/, harian/ (dan nowcast/
#                bila ada), masing-masing dgn feature_cols.json
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GBM_DIR = os.getenv("GBM_DIR", os.path.join(ROOT_DIR, "models", "gbm"))
CATBOOST_DIR = os.getenv("CATBOOST_DIR", os.path.join(ROOT_DIR, "models", "catboost"))
DB_PATH = os.getenv("DB_PATH", os.path.join(ROOT_DIR, "data", "fungisense.db"))

# Interval scheduler forecast (detik). Produksi = 300 (5 menit). Untuk replay
# yang dipercepat, set kecil (mis. 5) supaya forecast ikut ter-update.
FORECAST_INTERVAL_SEC = float(os.getenv("FORECAST_INTERVAL_SEC", "300"))

# Riwayat yang dibaca per device saat forecast. CatBoost harian butuh lag 14
# hari + rolling 6 hari, jadi minimal ~21 hari.
HISTORY_DAYS = int(os.getenv("HISTORY_DAYS", "21"))

DEVICE_MAP = {
    1: "Bara Alam Sejahtera - Kumbung 1",
    4: "Bara Alam Sejahtera - Kumbung 2",
    5: "Jamur Restu Bunda - Kumbung 1",
    6: "Jamur Restu Bunda - Kumbung 2",
    7: "Jamur Restu Bunda - Kumbung 3",
    8: "Jamur Restu Bunda - Kumbung 4",
    9: "Subur Makmur Baru - Kumbung 1",
    10: "Subur Makmur Baru - Kumbung 2",
    11: "Subur Makmur Baru - Kumbung 3",
}
PARAMS = ["temperature", "humidity", "carbondioxide"]

# Horizon yang ditampilkan ke user (Skema ProSada): kode -> (skala, nilai)
HORIZONS = {
    "5m": ("granular", 5), "10m": ("granular", 10), "15m": ("granular", 15),
    "20m": ("granular", 20), "25m": ("granular", 25), "30m": ("granular", 30),
    "1h": ("hourly", 1), "3h": ("hourly", 3), "6h": ("hourly", 6),
    "1d": ("daily", 1), "3d": ("daily", 3), "7d": ("daily", 7),
}
HORIZON_MINUTES = {
    code: v * {"granular": 1, "hourly": 60, "daily": 1440}[scale]
    for code, (scale, v) in HORIZONS.items()
}

# Sumber model terpilih per (parameter, horizon). "gbm" = production_*.pkl
# dari Forecast_Model1, "catboost" = Forecast_Model2. Selain yang tercantum di
# sini, default-nya "gbm".
MODEL_CHOICE = {
    ("carbondioxide", "6h"): "catboost",
    ("temperature", "7d"): "catboost",
    ("humidity", "7d"): "catboost",
    ("carbondioxide", "7d"): "catboost",
}

# Label horizon di file CatBoost (lihat notebook: HORIZON_NOWCAST/JAM/HARIAN)
CATBOOST_LABEL = {
    "5m": ("nowcast", "5m"), "10m": ("nowcast", "10m"), "15m": ("nowcast", "15m"),
    "20m": ("nowcast", "20m"), "25m": ("nowcast", "25m"), "30m": ("nowcast", "30m"),
    "1h": ("jam", "1jam"), "3h": ("jam", "3jam"), "6h": ("jam", "6jam"),
    "1d": ("harian", "1hari"), "3d": ("harian", "3hari"), "7d": ("harian", "7hari"),
}

# Threshold default dari Skema ProSada (dipakai jika configured_thresholds.json
# tidak ada / tidak memuat device tsb).
DEFAULT_THRESHOLDS = {
    "temperature":   {"min_kritis": 18, "min_peringatan": 22,  "maks_peringatan": 28,   "maks_kritis": 30},
    "humidity":      {"min_kritis": 70, "min_peringatan": 80,  "maks_peringatan": 90,   "maks_kritis": 98},
    "carbondioxide": {"min_kritis": 1,  "min_peringatan": 500, "maks_peringatan": 1000, "maks_kritis": 1500},
}

# Rekomendasi tindakan otomatis (tabel regulasi Skema ProSada)
ACTIONS = {
    ("temperature", "tinggi"): "Nyalakan exhaust fan untuk menurunkan suhu.",
    ("temperature", "rendah"): "Matikan exhaust fan jika aktif dan minimalkan pertukaran udara.",
    ("humidity", "rendah"): "Nyalakan water sprayer/mist maker untuk meningkatkan kelembapan.",
    ("humidity", "tinggi"): "Nyalakan exhaust fan untuk mengurangi kelembapan.",
    ("carbondioxide", "tinggi"): "Nyalakan exhaust fan untuk membuang udara kaya CO2.",
    ("carbondioxide", "rendah"): "Kurangi ventilasi berlebih dan evaluasi sirkulasi udara.",
}

# Rekomendasi status aktuator per kondisi (tabel regulasi Skema ProSada).
# "ON"/"OFF" = alat yang disarankan dinyalakan/dimatikan.
ACTUATOR_RULES = {
    ("temperature", "tinggi"): {"fan": "ON"},
    ("temperature", "rendah"): {"fan": "OFF"},
    ("humidity", "rendah"): {"sprayer": "ON"},
    ("humidity", "tinggi"): {"fan": "ON", "sprayer": "OFF"},
    ("carbondioxide", "tinggi"): {"fan": "ON"},
    ("carbondioxide", "rendah"): {"fan": "OFF"},
}
# Horizon forecast yang dipakai untuk aksi dini aktuator (horizon lebih jauh
# hanya jadi peringatan, terlalu jauh untuk menyalakan alat sekarang).
ACTUATOR_HORIZONS = ["5m", "10m", "15m", "20m", "25m", "30m"]
