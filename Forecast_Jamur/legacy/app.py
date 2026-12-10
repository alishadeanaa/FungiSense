"""
Fungi-Sense Greenhouse Forecasting - Simulation Dashboard
=====================================================
Dashboard simulasi Streamlit untuk sistem forecasting kondisi lingkungan
greenhouse (suhu, kelembapan, CO2) pada platform Fungi-Sense.

Cara menjalankan:
    1. LEGACY: digantikan dashboard FastAPI (forecast_api/). Secara default membaca
       artefak di ../models/gbm (latest/, configured_thresholds.json,
       feature_columns_*.json); folder lain bisa diisi di sidebar. File
       *_model_metrics.csv dari Forecast_Model1.ipynb opsional.
    2. Install dependency:
       pip install streamlit pandas numpy joblib xgboost scikit-learn plotly
       (opsional, untuk auto-refresh berkala: pip install streamlit-autorefresh)
    3. Jalankan:
       streamlit run legacy/app.py   (dari folder Forecast_Jamur/)

Sumber data live: Google Sheets (harus dibagikan sebagai "Anyone with the link
can view"). Data baru yang masuk ke spreadsheet akan otomatis terbaca ulang
oleh dashboard mengikuti interval refresh yang dipilih di sidebar.

Catatan tampilan: seluruh warna latar dan tema dikunci secara eksplisit lewat
CSS (tidak bergantung pada tema terang/gelap bawaan Streamlit di komputer
masing-masing orang), supaya tampilannya konsisten untuk presentasi di
perangkat mana pun.
"""

import os
import json
from contextlib import contextmanager
from datetime import timedelta

import joblib
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

try:
    from streamlit_autorefresh import st_autorefresh
    HAS_AUTOREFRESH = True
except ImportError:
    HAS_AUTOREFRESH = False


# =============================================================================
# 1. KONFIGURASI DASAR
# =============================================================================

st.set_page_config(
    page_title="Fungi-Sense Greenhouse Forecasting",
    layout="wide",
    initial_sidebar_state="expanded",
)

DEFAULT_SHEET_ID = "1Z-SxXqZirsRwedK_pIPmBKG3-3V7e2UxJDyHmrSOxXA"
DEFAULT_SHEET_GID = "0"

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
CLIENT_OF_DEVICE = {k: v.split(" - ")[0] for k, v in DEVICE_MAP.items()}
CLIENTS = sorted(set(CLIENT_OF_DEVICE.values()))

PARAMS = ["temperature", "humidity", "carbondioxide"]
PARAM_LABEL = {"temperature": "Suhu", "humidity": "Kelembapan", "carbondioxide": "CO2"}
PARAM_UNIT = {"temperature": "C", "humidity": "%RH", "carbondioxide": "ppm"}
PARAM_COLOR = {"temperature": "#e4572e", "humidity": "#2e86ab", "carbondioxide": "#5a9367"}

GRANULAR_HORIZONS_MIN = [5, 10, 15, 20, 25, 30]
HOURLY_HORIZONS = [1, 3, 6]
DAILY_HORIZONS = [1, 3]
LAG_MINUTES = [5, 10, 15, 30, 60]
HOURLY_LAG_HOURS = [1, 2, 3, 6, 12, 24]
DAILY_LAG_DAYS = [1, 2, 3, 7]

STATUS_COLOR = {
    "Normal": "#1f9d55",
    "Peringatan": "#e8a33d",
    "Kritis": "#d64545",
    "N/A": "#9aa5b1",
}
STATUS_BG = {
    "Normal": "#e8f6ee",
    "Peringatan": "#fdf3e6",
    "Kritis": "#fbebeb",
    "N/A": "#eef0f2",
}

CARD_TEXT = "#1c2620"
CARD_SUBTEXT = "#5c6a63"


# =============================================================================
# 2. CSS - TEMA DIKUNCI EKSPLISIT, MODERN, BERSIH, TANPA EMOJI
# =============================================================================

st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

    html, body, [class*="css"] {
        font-family: 'Inter', -apple-system, sans-serif;
    }

    #MainMenu, footer, header {visibility: hidden;}

    /* ---------- Kunci shell aplikasi jadi gelap, tidak tergantung tema lokal ---------- */
    [data-testid="stAppViewContainer"],
    [data-testid="stAppViewContainer"] > .main,
    .stApp {
        background: linear-gradient(180deg, #0b1512 0%, #0e1a16 100%) !important;
    }
    [data-testid="stHeader"] {
        background: transparent !important;
    }

    .block-container {
        padding-top: 1.6rem;
        padding-bottom: 3rem;
        max-width: 1400px;
    }

    /* Teks default di atas shell gelap (di luar kartu putih) dibuat terang */
    .block-container > div, .block-container {
        color: #d7e0da;
    }
    .block-container h1, .block-container h2, .block-container h3,
    .block-container h4, .block-container h5, .block-container h6 {
        color: #eef4f0;
    }
    .block-container p, .block-container span, .block-container label,
    .block-container li, .block-container small {
        color: #c3cec7;
    }
    .block-container .stCaption, .block-container [data-testid="stCaptionContainer"] {
        color: #93a29a !important;
    }

    /* ---------- Header banner ---------- */
    .app-header {
        background: linear-gradient(120deg, #10312b 0%, #1f5f4f 55%, #2f8f6f 100%);
        border-radius: 16px;
        padding: 28px 34px;
        margin-bottom: 22px;
        box-shadow: 0 8px 24px rgba(16, 49, 43, 0.25);
    }
    .app-header h1 {
        color: #ffffff !important;
        font-size: 26px;
        font-weight: 800;
        margin: 0 0 4px 0;
        letter-spacing: -0.02em;
    }
    .app-header p {
        color: #d7ece3 !important;
        font-size: 14px;
        margin: 0;
        font-weight: 400;
    }
    .app-header .badge-row {
        margin-top: 14px;
        display: flex;
        gap: 10px;
        flex-wrap: wrap;
    }
    .hdr-chip {
        background: rgba(255,255,255,0.14);
        border: 1px solid rgba(255,255,255,0.22);
        color: #f1f7f4 !important;
        padding: 5px 12px;
        border-radius: 20px;
        font-size: 12px;
        font-weight: 500;
        display: inline-block;
    }

    /* ---------- KPI cards ---------- */
    .kpi-card {
        background: #ffffff;
        border: 1px solid #eaeef1;
        border-radius: 14px;
        padding: 18px 20px;
        box-shadow: 0 2px 10px rgba(15, 23, 42, 0.14);
        height: 100%;
    }
    .kpi-label {
        font-size: 12.5px;
        color: #6b7684 !important;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.04em;
        margin-bottom: 6px;
    }
    .kpi-value {
        font-size: 30px;
        font-weight: 800;
        color: #16211d !important;
        line-height: 1.1;
    }
    .kpi-unit {
        font-size: 14px;
        font-weight: 500;
        color: #8a94a1 !important;
    }
    .kpi-delta {
        font-size: 12.5px;
        color: #6b7684 !important;
        margin-top: 6px;
    }
    .status-pill {
        display: inline-block;
        padding: 3px 12px;
        border-radius: 20px;
        font-size: 12px;
        font-weight: 700;
        color: #ffffff !important;
        margin-top: 10px;
    }

    /* ---------- Kartu konten (st.container(border=True)) ---------- */
    div[data-testid="stVerticalBlockBorderWrapper"] {
        background: #ffffff !important;
        border: 1px solid #e4e9e6 !important;
        border-radius: 14px !important;
        box-shadow: 0 2px 14px rgba(15, 23, 42, 0.14);
        margin-bottom: 4px;
    }
    div[data-testid="stVerticalBlockBorderWrapper"] > div {
        background: transparent !important;
    }
    /* Paksa semua teks di dalam kartu putih jadi gelap & terbaca */
    div[data-testid="stVerticalBlockBorderWrapper"] h1,
    div[data-testid="stVerticalBlockBorderWrapper"] h2,
    div[data-testid="stVerticalBlockBorderWrapper"] h3,
    div[data-testid="stVerticalBlockBorderWrapper"] h4,
    div[data-testid="stVerticalBlockBorderWrapper"] h5,
    div[data-testid="stVerticalBlockBorderWrapper"] p,
    div[data-testid="stVerticalBlockBorderWrapper"] span,
    div[data-testid="stVerticalBlockBorderWrapper"] label,
    div[data-testid="stVerticalBlockBorderWrapper"] li,
    div[data-testid="stVerticalBlockBorderWrapper"] small,
    div[data-testid="stVerticalBlockBorderWrapper"] [data-testid="stCaptionContainer"],
    div[data-testid="stVerticalBlockBorderWrapper"] [data-testid="stMarkdownContainer"] {
        color: #1c2620 !important;
    }
    div[data-testid="stVerticalBlockBorderWrapper"] [data-testid="stCaptionContainer"] * {
        color: #6b7684 !important;
    }

    .card-title {
        font-size: 16px;
        font-weight: 700;
        color: #16211d !important;
        margin-bottom: 2px;
    }
    .card-sub {
        font-size: 13px;
        color: #7a8290 !important;
        margin-bottom: 6px;
    }

    .info-note {
        background: #f2f7f4;
        border-left: 3px solid #2f8f6f;
        border-radius: 8px;
        padding: 10px 14px;
        font-size: 13px;
        color: #274038 !important;
        margin: 10px 0;
    }
    .warn-note {
        background: #fdf3e6;
        border-left: 3px solid #e8a33d;
        border-radius: 8px;
        padding: 10px 14px;
        font-size: 13px;
        color: #5c4111 !important;
        margin: 10px 0;
    }
    .crit-note {
        background: #fbebeb;
        border-left: 3px solid #d64545;
        border-radius: 8px;
        padding: 10px 14px;
        font-size: 13px;
        color: #5c1a1a !important;
        margin: 10px 0;
    }
    .info-note *, .warn-note *, .crit-note * {
        color: inherit !important;
    }

    /* ---------- dataframe ---------- */
    [data-testid="stDataFrame"] {
        border-radius: 10px;
        overflow: hidden;
        border: 1px solid #e4e9e6;
    }

    /* ---------- sidebar ---------- */
    section[data-testid="stSidebar"] {
        background-color: #101c18 !important;
    }
    section[data-testid="stSidebar"] * {
        color: #e6ede9 !important;
    }
    section[data-testid="stSidebar"] .stSelectbox label,
    section[data-testid="stSidebar"] .stSlider label,
    section[data-testid="stSidebar"] .stTextInput label {
        color: #b7c4bd !important;
        font-size: 12.5px;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.03em;
    }
    section[data-testid="stSidebar"] input {
        color: #eef4f0 !important;
    }

    /* ---------- tabs ---------- */
    .stTabs [data-baseweb="tab-list"] {
        gap: 4px;
        border-bottom: 1px solid #24352d;
    }
    .stTabs [data-baseweb="tab"] {
        height: 42px;
        border-radius: 8px 8px 0 0;
        padding: 0 16px;
        font-weight: 600;
        font-size: 13.5px;
    }
    .stTabs [data-baseweb="tab"] p {
        color: #9fb0a6 !important;
    }
    .stTabs [aria-selected="true"] p {
        color: #ffffff !important;
        font-weight: 700;
    }

    /* ---------- radio buttons (dipakai di dalam kartu putih) ---------- */
    div[data-testid="stVerticalBlockBorderWrapper"] .stRadio [role="radiogroup"] label {
        background: #f3f6f4;
        border-radius: 8px;
        padding: 4px 12px;
        margin-right: 4px;
    }

    /* ---------- expander di shell gelap ---------- */
    .streamlit-expanderHeader, [data-testid="stExpander"] summary {
        color: #d7e0da !important;
    }
    [data-testid="stExpander"] {
        background: #10201a;
        border: 1px solid #24352d;
        border-radius: 10px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


@contextmanager
def card():
    """Kartu konten putih (Streamlit container asli, bukan div manual) yang bisa
    membungkus widget apa pun (radio, chart, tabel) secara benar."""
    container = st.container(border=True)
    with container:
        yield container


def card_header(title, subtitle=None):
    html = f'<div class="card-title">{title}</div>'
    if subtitle:
        html += f'<div class="card-sub">{subtitle}</div>'
    st.markdown(html, unsafe_allow_html=True)


# =============================================================================
# 3. FUNGSI INTI (mengikuti persis logika di notebook Forecast_Model1.ipynb)
# =============================================================================

def style_status_cells(styler, subset, color_fn):
    """Kompatibilitas pandas >= 2.1 (Styler.applymap -> Styler.map), sekaligus
    memaksa latar tabel putih supaya tidak tergantung tema Streamlit lokal."""
    styler = styler.set_properties(**{"background-color": "#ffffff", "color": CARD_TEXT})
    if hasattr(styler, "map"):
        return styler.map(color_fn, subset=subset)
    return styler.applymap(color_fn, subset=subset)


def classify_status(value, thresholds):
    if value is None or thresholds is None or pd.isna(value):
        return "N/A"
    if value <= thresholds["min_kritis"] or value >= thresholds["maks_kritis"]:
        return "Kritis"
    if value <= thresholds["min_peringatan"] or value >= thresholds["maks_peringatan"]:
        return "Peringatan"
    return "Normal"


def _align_to_feature_cols(row_dict, feature_cols):
    input_row = pd.DataFrame([row_dict])
    for col in feature_cols:
        if col not in input_row.columns:
            input_row[col] = 0
    return input_row[feature_cols]


def build_granular_features(history_df, device_id, feature_cols):
    history_df = history_df.sort_values("recorded_at").reset_index(drop=True)
    latest = history_df.iloc[-1]
    row = {}

    hour_float = latest["recorded_at"].hour + latest["recorded_at"].minute / 60
    row["hour_sin"] = np.sin(2 * np.pi * hour_float / 24)
    row["hour_cos"] = np.cos(2 * np.pi * hour_float / 24)
    dow = latest["recorded_at"].dayofweek
    row["dow_sin"] = np.sin(2 * np.pi * dow / 7)
    row["dow_cos"] = np.cos(2 * np.pi * dow / 7)

    for param in PARAMS:
        row[param] = latest[param]
        for lag_m in LAG_MINUTES:
            steps = lag_m // 5
            idx = len(history_df) - 1 - steps
            row[f"{param}_lag{lag_m}m"] = history_df[param].iloc[idx] if idx >= 0 else latest[param]
        last6 = history_df[param].iloc[-7:-1] if len(history_df) >= 7 else history_df[param].iloc[:-1]
        row[f"{param}_roll_mean_30m"] = last6.mean() if len(last6) else latest[param]
        row[f"{param}_roll_std_30m"] = last6.std() if len(last6) > 1 else 0.0
        row[f"{param}_diff_5m"] = latest[param] - history_df[param].iloc[-2] if len(history_df) >= 2 else 0.0

    for loc_col in [c for c in feature_cols if c.startswith("loc_")]:
        row[loc_col] = 1 if loc_col == f"loc_{DEVICE_MAP[device_id]}" else 0

    return _align_to_feature_cols(row, feature_cols)


def build_hourly_features(history_hourly, device_id, feature_cols):
    history_hourly = history_hourly.sort_values("period_start").reset_index(drop=True)
    latest = history_hourly.iloc[-1]
    row = {}

    row["hour_sin"] = np.sin(2 * np.pi * latest["period_start"].hour / 24)
    row["hour_cos"] = np.cos(2 * np.pi * latest["period_start"].hour / 24)
    dow = latest["period_start"].dayofweek
    row["dow_sin"] = np.sin(2 * np.pi * dow / 7)
    row["dow_cos"] = np.cos(2 * np.pi * dow / 7)

    for param in PARAMS:
        row[param] = latest[param]
        for lag in HOURLY_LAG_HOURS:
            idx = len(history_hourly) - 1 - lag
            row[f"{param}_lag{lag}h"] = history_hourly[param].iloc[idx] if idx >= 0 else latest[param]
        last6 = history_hourly[param].iloc[-7:-1] if len(history_hourly) >= 7 else history_hourly[param].iloc[:-1]
        row[f"{param}_roll_mean_6h"] = last6.mean() if len(last6) else latest[param]
        row[f"{param}_roll_std_6h"] = last6.std() if len(last6) > 1 else 0.0

    for loc_col in [c for c in feature_cols if c.startswith("loc_")]:
        row[loc_col] = 1 if loc_col == f"loc_{DEVICE_MAP[device_id]}" else 0

    return _align_to_feature_cols(row, feature_cols)


def build_daily_features(history_daily, device_id, feature_cols):
    history_daily = history_daily.sort_values("period_start").reset_index(drop=True)
    latest = history_daily.iloc[-1]
    row = {}

    dow = latest["period_start"].dayofweek
    row["dow_sin"] = np.sin(2 * np.pi * dow / 7)
    row["dow_cos"] = np.cos(2 * np.pi * dow / 7)

    for param in PARAMS:
        row[param] = latest[param]
        for lag in DAILY_LAG_DAYS:
            idx = len(history_daily) - 1 - lag
            row[f"{param}_lag{lag}d"] = history_daily[param].iloc[idx] if idx >= 0 else latest[param]
        last3 = history_daily[param].iloc[-4:-1] if len(history_daily) >= 4 else history_daily[param].iloc[:-1]
        row[f"{param}_roll_mean_3d"] = last3.mean() if len(last3) else latest[param]

    for loc_col in [c for c in feature_cols if c.startswith("loc_")]:
        row[loc_col] = 1 if loc_col == f"loc_{DEVICE_MAP[device_id]}" else 0

    return _align_to_feature_cols(row, feature_cols)


def resample_device(df_device, freq):
    g = df_device.set_index("recorded_at").sort_index()
    agg = g[PARAMS].resample(freq).mean().dropna()
    agg = agg.reset_index().rename(columns={"recorded_at": "period_start"})
    return agg


def predict_granular(history_df, device_id, models, thresholds, feature_cols):
    X_input = build_granular_features(history_df, device_id, feature_cols)
    anchor_time = history_df["recorded_at"].iloc[-1]
    rows = []
    for m in GRANULAR_HORIZONS_MIN:
        point = {"horizon_label": f"+{m} menit", "horizon_value": m, "waktu": anchor_time + timedelta(minutes=m)}
        for param in PARAMS:
            key = (param, m)
            if key not in models["granular"]:
                point[param] = np.nan
                point[f"{param}_status"] = "N/A"
                continue
            pred_value = float(models["granular"][key].predict(X_input)[0])
            point[param] = round(pred_value, 2)
            t = thresholds.get(param, {}).get(device_id) if thresholds else None
            point[f"{param}_status"] = classify_status(pred_value, t)
        rows.append(point)
    return pd.DataFrame(rows), X_input, anchor_time


def predict_hourly_live(history_hourly, device_id, models, thresholds, feature_cols):
    X_input = build_hourly_features(history_hourly, device_id, feature_cols)
    anchor_time = history_hourly["period_start"].iloc[-1]
    rows = []
    for h in HOURLY_HORIZONS:
        point = {"horizon_label": f"+{h} jam", "horizon_value": h, "waktu": anchor_time + timedelta(hours=h)}
        for param in PARAMS:
            key = (param, h)
            if key not in models["hourly"]:
                point[param] = np.nan
                point[f"{param}_status"] = "N/A"
                continue
            pred_value = float(models["hourly"][key].predict(X_input)[0])
            point[param] = round(pred_value, 2)
            t = thresholds.get(param, {}).get(device_id) if thresholds else None
            point[f"{param}_status"] = classify_status(pred_value, t)
        rows.append(point)
    return pd.DataFrame(rows), anchor_time


def predict_daily_live(history_daily, device_id, models, thresholds, feature_cols):
    X_input = build_daily_features(history_daily, device_id, feature_cols)
    anchor_time = history_daily["period_start"].iloc[-1]
    rows = []
    for d in DAILY_HORIZONS:
        point = {"horizon_label": f"+{d} hari", "horizon_value": d, "waktu": anchor_time + timedelta(days=d)}
        for param in PARAMS:
            key = (param, d)
            if key not in models["daily"]:
                point[param] = np.nan
                point[f"{param}_status"] = "N/A"
                continue
            pred_value = float(models["daily"][key].predict(X_input)[0])
            point[param] = round(pred_value, 2)
            t = thresholds.get(param, {}).get(device_id) if thresholds else None
            point[f"{param}_status"] = classify_status(pred_value, t)
        rows.append(point)
    return pd.DataFrame(rows), anchor_time


# =============================================================================
# 4. LOADER (artefak model - cache_resource, data sensor - cache_data dgn TTL)
# =============================================================================

@st.cache_resource(show_spinner=False)
def load_thresholds(base_dir):
    path = os.path.join(base_dir, "configured_thresholds.json")
    if not os.path.exists(path):
        return None
    with open(path) as f:
        raw = json.load(f)
    return {param: {int(k): v for k, v in dev_dict.items()} for param, dev_dict in raw.items()}


@st.cache_resource(show_spinner=False)
def load_feature_columns(base_dir):
    files = {
        "granular": "feature_columns_granular.json",
        "hourly": "feature_columns_hourly.json",
        "daily": "feature_columns_daily.json",
    }
    cols = {}
    for key, fname in files.items():
        path = os.path.join(base_dir, fname)
        cols[key] = json.load(open(path)) if os.path.exists(path) else None
    return cols


@st.cache_resource(show_spinner=False)
def load_all_models(base_dir):
    model_dir = os.path.join(base_dir, "latest")
    if not os.path.isdir(model_dir):  # folder output notebook: <base>/models/latest
        model_dir = os.path.join(base_dir, "models", "latest")
    models = {"granular": {}, "hourly": {}, "daily": {}, "quantile": {}, "missing": []}

    def try_load(fname):
        path = os.path.join(model_dir, fname)
        if os.path.exists(path):
            try:
                return joblib.load(path)
            except Exception:
                models["missing"].append(fname + " (gagal dibaca)")
                return None
        models["missing"].append(fname)
        return None

    for param in PARAMS:
        for m in GRANULAR_HORIZONS_MIN:
            mdl = try_load(f"production_{param}_{m}m.pkl")
            if mdl is not None:
                models["granular"][(param, m)] = mdl
        for h in HOURLY_HORIZONS:
            mdl = try_load(f"production_{param}_{h}h.pkl")
            if mdl is not None:
                models["hourly"][(param, h)] = mdl
        for d in DAILY_HORIZONS:
            mdl = try_load(f"production_{param}_{d}d.pkl")
            if mdl is not None:
                models["daily"][(param, d)] = mdl

    for q in (10, 50, 90):
        mdl = try_load(f"production_temperature_15m_quantile_{q}.pkl")
        if mdl is not None:
            models["quantile"][q] = mdl

    return models


@st.cache_data(show_spinner=False)
def load_metrics_csv(base_dir):
    files = {
        "granular": "granular_model_metrics.csv",
        "hourly": "hourly_model_metrics.csv",
        "daily": "daily_model_metrics.csv",
        "summary": "model_metrics_summary.csv",
        "loc_granular": "performa_per_lokasi_granular.csv",
        "loc_hourly": "performa_per_lokasi_hourly.csv",
        "loc_daily": "performa_per_lokasi_daily.csv",
        "loc_15_30": "performa_per_lokasi_15_30menit.csv",
    }
    out = {}
    for key, fname in files.items():
        path = os.path.join(base_dir, fname)
        out[key] = pd.read_csv(path) if os.path.exists(path) else None
    return out


@st.cache_data(ttl=45, show_spinner="Mengambil data sensor terbaru dari Google Sheets...")
def load_sensor_data(csv_url, fallback_url=None):
    try:
        df = pd.read_csv(csv_url)
    except Exception as primary_exc:
        # Penyebab paling umum error di sini: GID (nomor tab) yang dipakai tidak
        # cocok dengan tab data yang sebenarnya. Coba ulang tanpa GID (Google
        # akan otomatis memakai sheet/tab pertama) sebelum benar-benar gagal.
        if fallback_url:
            try:
                df = pd.read_csv(fallback_url)
            except Exception:
                raise primary_exc
        else:
            raise primary_exc
    df.columns = [str(c).strip().lower() for c in df.columns]

    required = {"device_id", "temperature", "humidity", "carbondioxide", "recorded_at"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Kolom berikut tidak ditemukan di spreadsheet: {sorted(missing)}")

    try:
        df["recorded_at"] = pd.to_datetime(df["recorded_at"], format="mixed", errors="coerce")
    except (TypeError, ValueError):
        df["recorded_at"] = pd.to_datetime(df["recorded_at"], errors="coerce")

    df = df.dropna(subset=["recorded_at", "device_id"]).copy()
    df["device_id"] = pd.to_numeric(df["device_id"], errors="coerce")
    df = df.dropna(subset=["device_id"])
    df["device_id"] = df["device_id"].astype(int)

    for col in PARAMS:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna(subset=PARAMS)

    df = df[df["device_id"].isin(DEVICE_MAP.keys())].copy()
    df["location"] = df["device_id"].map(DEVICE_MAP)
    df["client"] = df["device_id"].map(CLIENT_OF_DEVICE)
    df = df.sort_values(["device_id", "recorded_at"]).reset_index(drop=True)
    return df


# =============================================================================
# 5. SIDEBAR
# =============================================================================

with st.sidebar:
    st.markdown("### Fungi-Sense Forecasting")
    st.caption("Panel simulasi forecasting greenhouse")

    with st.expander("Pengaturan sumber data", expanded=False):
        sheet_id_input = st.text_input("Google Sheet ID", value=DEFAULT_SHEET_ID)
        sheet_gid_input = st.text_input("Sheet GID (tab)", value=DEFAULT_SHEET_GID)
        base_dir_input = st.text_input("Folder artefak model", value=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "models", "gbm"))
        refresh_seconds = st.slider("Interval refresh data (detik)", 15, 300, 45, step=15)

    sheet_csv_url = (
        f"https://docs.google.com/spreadsheets/d/{sheet_id_input}/export?format=csv&gid={sheet_gid_input}"
    )
    sheet_csv_fallback_url = (
        f"https://docs.google.com/spreadsheets/d/{sheet_id_input}/export?format=csv"
    )
    base_dir = base_dir_input if base_dir_input.strip() else "."

    st.markdown("---")

    auto_refresh_on = st.toggle("Auto-refresh berkala", value=False)
    if auto_refresh_on:
        if HAS_AUTOREFRESH:
            st_autorefresh(interval=refresh_seconds * 1000, key="autorefresh_timer")
        else:
            st.caption("Install `streamlit-autorefresh` agar refresh berjalan otomatis tanpa interaksi.")

    if st.button("Refresh data sekarang", use_container_width=True):
        load_sensor_data.clear()
        st.rerun()

    st.markdown("---")
    st.markdown("#### Pilih Lokasi Kumbung")

    client_filter = st.selectbox("Perusahaan", ["Semua"] + CLIENTS, index=0)
    if client_filter == "Semua":
        device_options = list(DEVICE_MAP.keys())
    else:
        device_options = [k for k, v in CLIENT_OF_DEVICE.items() if v == client_filter]

    selected_device = st.selectbox(
        "Kumbung",
        device_options,
        format_func=lambda d: DEVICE_MAP[d],
        index=0,
    )


# =============================================================================
# 6. LOAD DATA & ARTEFAK
# =============================================================================

thresholds = load_thresholds(base_dir)
feature_cols = load_feature_columns(base_dir)
models = load_all_models(base_dir)
metrics = load_metrics_csv(base_dir)

data_error = None
df_all = pd.DataFrame()
try:
    df_all = load_sensor_data(sheet_csv_url, sheet_csv_fallback_url)
except Exception as exc:
    data_error = str(exc)

artifacts_ready = thresholds is not None and all(feature_cols.values())


# =============================================================================
# 7. HEADER
# =============================================================================

last_update_txt = "Belum ada data"
n_rows_txt = "0"
n_devices_txt = "0"
if not df_all.empty:
    last_update_txt = df_all["recorded_at"].max().strftime("%d %b %Y, %H:%M")
    n_rows_txt = f"{len(df_all):,}".replace(",", ".")
    n_devices_txt = str(df_all["device_id"].nunique())

st.markdown(
    f"""
    <div class="app-header">
        <h1>Fungi-Sense Greenhouse Forecasting</h1>
        <p>Simulasi forecasting proaktif kondisi lingkungan greenhouse - suhu, kelembapan, dan CO2,
        tiga skala waktu: granular, jam-an, dan harian.</p>
        <div class="badge-row">
            <span class="hdr-chip">Data terakhir: {last_update_txt}</span>
            <span class="hdr-chip">{n_rows_txt} baris data termuat</span>
            <span class="hdr-chip">{n_devices_txt} perangkat aktif</span>
            <span class="hdr-chip">Model produksi: XGBoost</span>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

if data_error:
    st.error(
        "Gagal mengambil data dari Google Sheets.\n\n"
        f"Detail: {data_error}\n\n"
        "Penyebab paling umum: (1) spreadsheet belum dibagikan sebagai "
        "'Anyone with the link - Viewer', atau (2) Sheet GID di sidebar tidak cocok "
        "dengan tab data yang sebenarnya. Buka spreadsheet, klik tab datanya, lalu lihat "
        "angka setelah '#gid=' pada URL browser - masukkan angka itu ke kolom Sheet GID "
        "di sidebar. Dashboard sudah otomatis mencoba ulang tanpa GID sebagai cadangan, "
        "namun bila tetap gagal berarti kemungkinan besar masalahnya ada di akses berbagi."
    )
    st.stop()

if df_all.empty:
    st.warning("Data sensor kosong atau belum bisa dibaca. Periksa isi spreadsheet Anda.")
    st.stop()

if not artifacts_ready:
    st.markdown(
        """
        <div class="warn-note">
        Sebagian file artefak model (configured_thresholds.json / feature_columns_*.json)
        belum ditemukan di folder yang diatur pada sidebar. Dashboard tetap menampilkan data
        live, namun bagian forecasting akan terbatas sampai file tersebut tersedia.
        </div>
        """,
        unsafe_allow_html=True,
    )

if models.get("missing"):
    with st.expander(f"Status berkas model ({len(models['missing'])} tidak ditemukan)", expanded=False):
        st.write(sorted(set(models["missing"])))


# =============================================================================
# 8. DATA UNTUK KUMBUNG TERPILIH
# =============================================================================

df_device = df_all[df_all["device_id"] == selected_device].sort_values("recorded_at").reset_index(drop=True)
device_label = DEVICE_MAP[selected_device]

if df_device.empty:
    st.warning(f"Tidak ada data untuk {device_label} pada spreadsheet saat ini.")
    st.stop()

latest_row = df_device.iloc[-1]
history_recent = df_device.tail(300)

thr_for_device = {p: thresholds[p][selected_device] for p in PARAMS} if thresholds else None


def value_30min_ago(df_dev, param):
    cutoff = df_dev["recorded_at"].iloc[-1] - timedelta(minutes=30)
    prior = df_dev[df_dev["recorded_at"] <= cutoff]
    if prior.empty:
        return None
    return prior[param].iloc[-1]


def chart_layout_defaults(fig, yaxis_title):
    fig.update_layout(
        plot_bgcolor="white",
        paper_bgcolor="white",
        font=dict(color="#1c2620", family="Inter, sans-serif"),
        yaxis_title=yaxis_title,
        xaxis=dict(gridcolor="#eef1ef"),
        yaxis=dict(gridcolor="#eef1ef"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
        margin=dict(l=10, r=10, t=10, b=10),
    )
    return fig


# =============================================================================
# 9. TABS
# =============================================================================

tab_overview, tab_granular, tab_hd, tab_compare, tab_perf, tab_about = st.tabs(
    [
        "Ringkasan Real-Time",
        "Forecast Granular",
        "Forecast Jam & Harian",
        "Perbandingan Lokasi",
        "Performa Model",
        "Tentang Sistem",
    ]
)


# ----------------------------------------------------------------------------
# TAB 1 - RINGKASAN REAL-TIME
# ----------------------------------------------------------------------------
with tab_overview:
    st.markdown(f"#### {device_label}")
    st.caption(f"Pembacaan sensor terakhir: {latest_row['recorded_at'].strftime('%d %b %Y, %H:%M')}")

    kpi_cols = st.columns(3)
    for col, param in zip(kpi_cols, PARAMS):
        current_val = latest_row[param]
        prior_val = value_30min_ago(df_device, param)
        delta_txt = "Tidak ada data pembanding"
        if prior_val is not None:
            delta = current_val - prior_val
            arrow = "naik" if delta > 0 else ("turun" if delta < 0 else "stabil")
            delta_txt = f"{arrow} {abs(delta):.2f} {PARAM_UNIT[param]} dari 30 menit lalu"
        status = classify_status(current_val, thr_for_device[param]) if thr_for_device else "N/A"
        color = STATUS_COLOR[status]

        with col:
            st.markdown(
                f"""
                <div class="kpi-card">
                    <div class="kpi-label">{PARAM_LABEL[param]}</div>
                    <div class="kpi-value">{current_val:.2f} <span class="kpi-unit">{PARAM_UNIT[param]}</span></div>
                    <div class="kpi-delta">{delta_txt}</div>
                    <span class="status-pill" style="background:{color};">{status}</span>
                </div>
                """,
                unsafe_allow_html=True,
            )

    st.markdown("<div style='height:16px'></div>", unsafe_allow_html=True)

    non_normal = [p for p in PARAMS if thr_for_device and classify_status(latest_row[p], thr_for_device[p]) != "Normal"]
    if non_normal:
        names = ", ".join(PARAM_LABEL[p] for p in non_normal)
        st.markdown(
            f"""<div class="crit-note">Kondisi saat ini memerlukan perhatian pada parameter: {names}.
            Lihat tab Forecast Granular untuk estimasi kapan tindakan pencegahan sebaiknya diambil.</div>""",
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            """<div class="info-note">Seluruh parameter berada dalam rentang Normal berdasarkan
            threshold produksi yang dikonfigurasi.</div>""",
            unsafe_allow_html=True,
        )

    st.markdown("<div style='height:16px'></div>", unsafe_allow_html=True)

    with card():
        card_header(
            "Tren Monitoring Real-Time",
            "Riwayat pembacaan sensor beserta pita threshold Peringatan dan Kritis",
        )

        chart_param = st.radio(
            "Parameter", PARAMS, horizontal=True, format_func=lambda p: PARAM_LABEL[p], key="overview_param"
        )
        fig = go.Figure()
        fig.add_trace(
            go.Scatter(
                x=history_recent["recorded_at"], y=history_recent[chart_param],
                mode="lines", name="Data Aktual",
                line=dict(color=PARAM_COLOR[chart_param], width=2),
            )
        )
        if thr_for_device:
            t = thr_for_device[chart_param]
            fig.add_hline(y=t["maks_kritis"], line_dash="dot", line_color="#d64545", annotation_text="Maks Kritis")
            fig.add_hline(y=t["maks_peringatan"], line_dash="dot", line_color="#e8a33d", annotation_text="Maks Peringatan")
            fig.add_hline(y=t["min_peringatan"], line_dash="dot", line_color="#e8a33d", annotation_text="Min Peringatan")
            fig.add_hline(y=t["min_kritis"], line_dash="dot", line_color="#d64545", annotation_text="Min Kritis")
        chart_layout_defaults(fig, f"{PARAM_LABEL[chart_param]} ({PARAM_UNIT[chart_param]})")
        fig.update_layout(height=380)
        st.plotly_chart(fig, use_container_width=True)


# ----------------------------------------------------------------------------
# TAB 2 - FORECAST GRANULAR (5-30 MENIT)
# ----------------------------------------------------------------------------
with tab_granular:
    if not models["granular"] or feature_cols["granular"] is None:
        st.info("Model granular belum tersedia di folder artefak. Bagian ini tidak dapat ditampilkan.")
    else:
        if len(df_device) < 13:
            st.markdown(
                """<div class="warn-note">Riwayat data untuk kumbung ini masih kurang dari 65 menit
                (minimum ideal untuk fitur lag 60 menit). Prediksi tetap dihasilkan dengan fallback,
                namun akurasinya bisa lebih rendah dari kondisi normal.</div>""",
                unsafe_allow_html=True,
            )
            st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)

        pred_df, X_input, anchor_time = predict_granular(
            df_device, selected_device, models, thresholds, feature_cols["granular"]
        )

        with card():
            card_header(
                "Forecast 5 - 30 Menit ke Depan",
                "Kontrol otomasi real-time: kapan sprayer / exhaust fan sebaiknya diaktifkan",
            )

            g_param = st.radio(
                "Parameter", PARAMS, horizontal=True, format_func=lambda p: PARAM_LABEL[p], key="granular_param"
            )

            hist_plot = df_device.tail(48)
            fig = go.Figure()
            fig.add_trace(
                go.Scatter(
                    x=hist_plot["recorded_at"], y=hist_plot[g_param],
                    mode="lines+markers", name="Data Historis (Aktual)",
                    line=dict(color="#2e86ab", width=2), marker=dict(size=4),
                )
            )
            forecast_x = [anchor_time] + pred_df["waktu"].tolist()
            forecast_y = [latest_row[g_param]] + pred_df[g_param].tolist()
            fig.add_trace(
                go.Scatter(
                    x=forecast_x, y=forecast_y,
                    mode="lines+markers", name="Prediksi",
                    line=dict(color="#e4572e", width=2, dash="dash"), marker=dict(size=6),
                )
            )

            if g_param == "temperature" and models["quantile"]:
                try:
                    p10 = float(models["quantile"][10].predict(X_input)[0])
                    p90 = float(models["quantile"][90].predict(X_input)[0])
                    t15_time = anchor_time + timedelta(minutes=15)
                    fig.add_trace(
                        go.Scatter(
                            x=[t15_time, t15_time], y=[p10, p90],
                            mode="lines", line=dict(color="#e4572e", width=8),
                            opacity=0.25, name="Interval p10-p90 (+15 menit)",
                        )
                    )
                except Exception:
                    pass

            if thr_for_device:
                t = thr_for_device[g_param]
                fig.add_hline(y=t["maks_kritis"], line_dash="dot", line_color="#d64545", annotation_text="Maks Kritis")
                fig.add_hline(y=t["maks_peringatan"], line_dash="dot", line_color="#e8a33d", annotation_text="Maks Peringatan")
                fig.add_hline(y=t["min_peringatan"], line_dash="dot", line_color="#e8a33d")
                fig.add_hline(y=t["min_kritis"], line_dash="dot", line_color="#d64545")

            chart_layout_defaults(fig, f"{PARAM_LABEL[g_param]} ({PARAM_UNIT[g_param]})")
            fig.update_layout(height=400)
            st.plotly_chart(fig, use_container_width=True)

        st.markdown("<div style='height:16px'></div>", unsafe_allow_html=True)

        with card():
            card_header("Tabel Prediksi Seluruh Parameter")

            display_df = pred_df[["horizon_label", "waktu"] + PARAMS + [f"{p}_status" for p in PARAMS]].copy()
            display_df["waktu"] = display_df["waktu"].dt.strftime("%H:%M")
            display_df = display_df.rename(columns={
                "horizon_label": "Horizon", "waktu": "Waktu",
                "temperature": "Suhu (C)", "humidity": "Kelembapan (%)", "carbondioxide": "CO2 (ppm)",
                "temperature_status": "Status Suhu", "humidity_status": "Status Kelembapan",
                "carbondioxide_status": "Status CO2",
            })

            def highlight_status(val):
                color = STATUS_COLOR.get(val, "#9aa5b1")
                return f"color: {color}; font-weight: 700;"

            styled = style_status_cells(
                display_df.style, ["Status Suhu", "Status Kelembapan", "Status CO2"], highlight_status
            )
            st.dataframe(styled, use_container_width=True, hide_index=True)

            first_alert = None
            for _, r in pred_df.iterrows():
                statuses = [r[f"{p}_status"] for p in PARAMS]
                if "Kritis" in statuses or "Peringatan" in statuses:
                    first_alert = r
                    break

            if first_alert is not None:
                worst = "Kritis" if "Kritis" in [first_alert[f"{p}_status"] for p in PARAMS] else "Peringatan"
                note_class = "crit-note" if worst == "Kritis" else "warn-note"
                st.markdown(
                    f"""<div class="{note_class}">Rekomendasi: status {worst} diperkirakan mulai muncul pada
                    horizon {first_alert['horizon_label']} ({first_alert['waktu'].strftime('%H:%M')}).
                    Pertimbangkan mengaktifkan aktuator (sprayer / exhaust fan) sebelum waktu tersebut
                    agar efek tunda aktuator tidak membuat kondisi overshoot.</div>""",
                    unsafe_allow_html=True,
                )
            else:
                st.markdown(
                    """<div class="info-note">Tidak ada indikasi status Peringatan atau Kritis pada
                    seluruh horizon 5 - 30 menit ke depan.</div>""",
                    unsafe_allow_html=True,
                )

            if g_param == "carbondioxide":
                st.markdown(
                    """<div class="warn-note">Catatan reliabilitas CO2: error absolut prediksi CO2
                    (kisaran 10-15 ppm) tetap perlu diwaspadai di sekitar batas threshold (500 / 1000 / 1500 ppm).
                    Untuk keputusan otomasi penuh di dekat batas kritis, sertakan margin/hysteresis tambahan
                    dan konfirmasi operator.</div>""",
                    unsafe_allow_html=True,
                )


# ----------------------------------------------------------------------------
# TAB 3 - FORECAST JAM & HARIAN
# ----------------------------------------------------------------------------
with tab_hd:
    sub_hourly, sub_daily = st.tabs(["Forecast Jam-an (1, 3, 6 Jam)", "Forecast Harian (1, 3 Hari)"])

    with sub_hourly:
        if not models["hourly"] or feature_cols["hourly"] is None:
            st.info("Model jam-an belum tersedia di folder artefak.")
        else:
            df_hourly_dev = resample_device(df_device, "1h")
            if len(df_hourly_dev) < 2:
                st.warning("Data historis terlalu sedikit untuk membentuk agregat per jam.")
            else:
                if len(df_hourly_dev) < 24:
                    st.markdown(
                        """<div class="warn-note">Riwayat jam-an tersedia kurang dari 24 jam (ideal untuk
                        fitur lag 24 jam). Prediksi tetap dihasilkan dengan fallback nilai terakhir.</div>""",
                        unsafe_allow_html=True,
                    )
                    st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)

                pred_h, anchor_h = predict_hourly_live(
                    df_hourly_dev, selected_device, models, thresholds, feature_cols["hourly"]
                )

                with card():
                    card_header(
                        "Early Warning 1, 3, dan 6 Jam ke Depan",
                        "Operator siap-siap sebelum kondisi kritis benar-benar terjadi",
                    )

                    h_param = st.radio(
                        "Parameter", PARAMS, horizontal=True, format_func=lambda p: PARAM_LABEL[p], key="hourly_param"
                    )

                    fig = go.Figure()
                    fig.add_trace(go.Scatter(
                        x=df_hourly_dev["period_start"].tail(48), y=df_hourly_dev[h_param].tail(48),
                        mode="lines+markers", name="Aktual (per jam)",
                        line=dict(color="#2e86ab", width=2), marker=dict(size=4),
                    ))
                    fx = [anchor_h] + pred_h["waktu"].tolist()
                    fy = [df_hourly_dev[h_param].iloc[-1]] + pred_h[h_param].tolist()
                    fig.add_trace(go.Scatter(
                        x=fx, y=fy, mode="lines+markers", name="Prediksi",
                        line=dict(color="#e4572e", width=2, dash="dash"), marker=dict(size=6),
                    ))
                    if thr_for_device:
                        t = thr_for_device[h_param]
                        fig.add_hline(y=t["maks_kritis"], line_dash="dot", line_color="#d64545")
                        fig.add_hline(y=t["maks_peringatan"], line_dash="dot", line_color="#e8a33d")
                        fig.add_hline(y=t["min_peringatan"], line_dash="dot", line_color="#e8a33d")
                        fig.add_hline(y=t["min_kritis"], line_dash="dot", line_color="#d64545")
                    chart_layout_defaults(fig, f"{PARAM_LABEL[h_param]} ({PARAM_UNIT[h_param]})")
                    fig.update_layout(height=380)
                    st.plotly_chart(fig, use_container_width=True)

                    disp = pred_h[["horizon_label", "waktu"] + PARAMS + [f"{p}_status" for p in PARAMS]].copy()
                    disp["waktu"] = disp["waktu"].dt.strftime("%d %b, %H:%M")
                    disp = disp.rename(columns={
                        "horizon_label": "Horizon", "waktu": "Waktu",
                        "temperature": "Suhu (C)", "humidity": "Kelembapan (%)", "carbondioxide": "CO2 (ppm)",
                        "temperature_status": "Status Suhu", "humidity_status": "Status Kelembapan",
                        "carbondioxide_status": "Status CO2",
                    })
                    styled_h = style_status_cells(
                        disp.style,
                        ["Status Suhu", "Status Kelembapan", "Status CO2"],
                        lambda v: f"color: {STATUS_COLOR.get(v, '#9aa5b1')}; font-weight: 700;",
                    )
                    st.dataframe(styled_h, use_container_width=True, hide_index=True)

    with sub_daily:
        if not models["daily"] or feature_cols["daily"] is None:
            st.info("Model harian belum tersedia di folder artefak.")
        else:
            df_daily_dev = resample_device(df_device, "1D")
            if len(df_daily_dev) < 2:
                st.warning("Data historis terlalu sedikit untuk membentuk agregat harian.")
            else:
                if len(df_daily_dev) < 7:
                    st.markdown(
                        """<div class="warn-note">Riwayat harian tersedia kurang dari 7 hari.
                        Hasil prediksi harian untuk kumbung ini sebaiknya dianggap sementara
                        sampai riwayat data lebih panjang.</div>""",
                        unsafe_allow_html=True,
                    )
                    st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)

                pred_d, anchor_d = predict_daily_live(
                    df_daily_dev, selected_device, models, thresholds, feature_cols["daily"]
                )

                with card():
                    card_header(
                        "Perencanaan Operasional 1 dan 3 Hari ke Depan",
                        "Untuk perencanaan, bukan alert mendadak",
                    )

                    d_param = st.radio(
                        "Parameter", PARAMS, horizontal=True, format_func=lambda p: PARAM_LABEL[p], key="daily_param"
                    )

                    fig = go.Figure()
                    fig.add_trace(go.Scatter(
                        x=df_daily_dev["period_start"], y=df_daily_dev[d_param],
                        mode="lines+markers", name="Aktual (rata-rata harian)",
                        line=dict(color="#2e86ab", width=2), marker=dict(size=5),
                    ))
                    fx = [anchor_d] + pred_d["waktu"].tolist()
                    fy = [df_daily_dev[d_param].iloc[-1]] + pred_d[d_param].tolist()
                    fig.add_trace(go.Scatter(
                        x=fx, y=fy, mode="lines+markers", name="Prediksi",
                        line=dict(color="#e4572e", width=2, dash="dash"), marker=dict(size=7),
                    ))
                    chart_layout_defaults(fig, f"{PARAM_LABEL[d_param]} ({PARAM_UNIT[d_param]})")
                    fig.update_layout(height=380)
                    st.plotly_chart(fig, use_container_width=True)

                    disp = pred_d[["horizon_label", "waktu"] + PARAMS + [f"{p}_status" for p in PARAMS]].copy()
                    disp["waktu"] = disp["waktu"].dt.strftime("%d %b %Y")
                    disp = disp.rename(columns={
                        "horizon_label": "Horizon", "waktu": "Tanggal",
                        "temperature": "Suhu (C)", "humidity": "Kelembapan (%)", "carbondioxide": "CO2 (ppm)",
                        "temperature_status": "Status Suhu", "humidity_status": "Status Kelembapan",
                        "carbondioxide_status": "Status CO2",
                    })
                    styled_d = style_status_cells(
                        disp.style,
                        ["Status Suhu", "Status Kelembapan", "Status CO2"],
                        lambda v: f"color: {STATUS_COLOR.get(v, '#9aa5b1')}; font-weight: 700;",
                    )
                    st.dataframe(styled_d, use_container_width=True, hide_index=True)

                    if CLIENT_OF_DEVICE[selected_device] == "Subur Makmur Baru":
                        st.markdown(
                            """<div class="warn-note">Kumbung ini berasal dari klien Subur Makmur Baru,
                            yang riwayat datanya masih relatif pendek (sekitar 31-33 hari). Model harian
                            untuk klien ini masih dianggap sementara / kurang stabil.</div>""",
                            unsafe_allow_html=True,
                        )


# ----------------------------------------------------------------------------
# TAB 4 - PERBANDINGAN LOKASI
# ----------------------------------------------------------------------------
with tab_compare:
    rows = []
    for device_id in DEVICE_MAP:
        d_data = df_all[df_all["device_id"] == device_id]
        if d_data.empty:
            continue
        last = d_data.sort_values("recorded_at").iloc[-1]
        row = {
            "Perusahaan": CLIENT_OF_DEVICE[device_id],
            "Kumbung": DEVICE_MAP[device_id],
            "Waktu Data": last["recorded_at"].strftime("%d %b, %H:%M"),
        }
        for p in PARAMS:
            row[PARAM_LABEL[p]] = round(last[p], 2)
            status = classify_status(last[p], thresholds[p][device_id]) if thresholds else "N/A"
            row[f"Status {PARAM_LABEL[p]}"] = status
        rows.append(row)

    with card():
        card_header(
            "Status Terkini - Seluruh Kumbung",
            "Perbandingan langsung antar klien dan kumbung, bukan hanya angka gabungan",
        )

        if rows:
            compare_df = pd.DataFrame(rows)
            status_cols = [f"Status {PARAM_LABEL[p]}" for p in PARAMS]
            styled_cmp = style_status_cells(
                compare_df.style,
                status_cols,
                lambda v: f"color: {STATUS_COLOR.get(v, '#9aa5b1')}; font-weight: 700;",
            )
            st.dataframe(styled_cmp, use_container_width=True, hide_index=True)

            alert_rows = compare_df[compare_df[status_cols].isin(["Peringatan", "Kritis"]).any(axis=1)]
            if not alert_rows.empty:
                names = ", ".join(alert_rows["Kumbung"].tolist())
                st.markdown(
                    f"""<div class="warn-note">Kumbung dengan status non-Normal saat ini: {names}.</div>""",
                    unsafe_allow_html=True,
                )
            else:
                st.markdown(
                    """<div class="info-note">Seluruh kumbung berada dalam status Normal saat ini.</div>""",
                    unsafe_allow_html=True,
                )
        else:
            st.info("Belum ada data untuk ditampilkan.")

    st.markdown("<div style='height:16px'></div>", unsafe_allow_html=True)

    with card():
        card_header("Perbandingan Nilai Antar Kumbung")
        cmp_param = st.radio(
            "Parameter", PARAMS, horizontal=True, format_func=lambda p: PARAM_LABEL[p], key="compare_param"
        )
        if rows:
            bar_fig = go.Figure(
                go.Bar(
                    x=compare_df["Kumbung"], y=compare_df[PARAM_LABEL[cmp_param]],
                    marker_color=[STATUS_COLOR.get(s, "#9aa5b1") for s in compare_df[f"Status {PARAM_LABEL[cmp_param]}"]],
                    text=compare_df[PARAM_LABEL[cmp_param]], textposition="outside",
                )
            )
            chart_layout_defaults(bar_fig, f"{PARAM_LABEL[cmp_param]} ({PARAM_UNIT[cmp_param]})")
            bar_fig.update_layout(height=380, margin=dict(l=10, r=10, t=10, b=90), xaxis_tickangle=-35)
            st.plotly_chart(bar_fig, use_container_width=True)


# ----------------------------------------------------------------------------
# TAB 5 - PERFORMA MODEL
# ----------------------------------------------------------------------------
with tab_perf:
    with card():
        card_header(
            "Akurasi Model per Skala Waktu",
            "RMSE / MAE dalam satuan asli tiap parameter, MAPE dipakai untuk membandingkan "
            "performa secara adil lintas parameter berbeda skala",
        )

        scale_choice = st.selectbox("Pilih skala", ["Granular (menit)", "Jam-an", "Harian"])
        key_map = {"Granular (menit)": "granular", "Jam-an": "hourly", "Harian": "daily"}
        m_df = metrics.get(key_map[scale_choice])

        if m_df is None or m_df.empty:
            st.info("File metrik untuk skala ini belum ditemukan di folder artefak.")
        else:
            horizon_col = [c for c in m_df.columns if "Horizon" in c or "horizon" in c]
            horizon_col = horizon_col[0] if horizon_col else m_df.columns[1]

            st.dataframe(m_df, use_container_width=True, hide_index=True)

            if "MAPE_percent" in m_df.columns and "Parameter" in m_df.columns:
                fig = go.Figure()
                for param in m_df["Parameter"].unique():
                    sub = m_df[m_df["Parameter"] == param]
                    fig.add_trace(go.Bar(
                        x=sub[horizon_col].astype(str), y=sub["MAPE_percent"],
                        name=PARAM_LABEL.get(param, param),
                        marker_color=PARAM_COLOR.get(param, "#5a9367"),
                    ))
                chart_layout_defaults(fig, "MAPE (%)")
                fig.update_layout(
                    barmode="group", height=380, margin=dict(l=10, r=10, t=30, b=10),
                    xaxis_title="Horizon", title="Perbandingan MAPE per Parameter dan Horizon",
                )
                st.plotly_chart(fig, use_container_width=True)

    st.markdown("<div style='height:16px'></div>", unsafe_allow_html=True)

    with card():
        card_header("Breakdown Performa per Kumbung / Perusahaan")
        loc_key_map = {"Granular (menit)": "loc_granular", "Jam-an": "loc_hourly", "Harian": "loc_daily"}
        loc_df = metrics.get(loc_key_map[scale_choice])
        if loc_df is None or loc_df.empty:
            st.info("File breakdown per lokasi untuk skala ini belum ditemukan.")
        else:
            st.dataframe(loc_df, use_container_width=True, hide_index=True)

    st.markdown("<div style='height:16px'></div>", unsafe_allow_html=True)

    st.markdown(
        """<div class="warn-note">
        Catatan reliabilitas CO2: RMSE mentah CO2 (sekitar 12-14 ppm) terlihat jauh lebih besar
        dibanding suhu (sekitar 0.09 C), namun ini murni karena perbedaan skala satuan, bukan indikasi
        model CO2 buruk. Dilihat dari MAPE, performa CO2 tetap baik secara relatif. Tetap disarankan
        menambahkan margin/hysteresis dan human oversight untuk keputusan otomasi dekat batas threshold CO2.
        </div>""",
        unsafe_allow_html=True,
    )


# ----------------------------------------------------------------------------
# TAB 6 - TENTANG SISTEM
# ----------------------------------------------------------------------------
with tab_about:
    with card():
        card_header("Latar Belakang")
        st.write(
            "Fungi-Sense memantau kondisi lingkungan budidaya (suhu, kelembapan, CO2) secara real-time lewat "
            "sensor IoT di tiap kumbung/greenhouse klien. Sistem reaktif yang berjalan sebelumnya baru "
            "memicu alert setelah ambang batas terlewati, sehingga rawan terhadap efek tunda aktuator, "
            "osilasi (hunting) di sekitar satu titik ambang, serta ketiadaan antisipasi dini. Forecasting "
            "dibangun untuk mengubah pendekatan ini menjadi proaktif."
        )

    st.markdown("<div style='height:16px'></div>", unsafe_allow_html=True)

    with card():
        card_header("Arsitektur Tiga Skala Waktu")
        arch_df = pd.DataFrame([
            {"Skala": "Granular", "Horizon": "5, 10, 15, 20, 25, 30 menit", "Kegunaan": "Kontrol otomasi real-time"},
            {"Skala": "Jam-an", "Horizon": "1, 3, 6 jam", "Kegunaan": "Early warning, operator siap-siap"},
            {"Skala": "Harian", "Horizon": "1, 3 hari", "Kegunaan": "Perencanaan operasional"},
        ])
        st.dataframe(arch_df, use_container_width=True, hide_index=True)
        st.write(
            "Setiap horizon dilatih sebagai model terpisah (pendekatan direct, bukan recursive) untuk "
            "menghindari akumulasi error yang membesar seiring bertambahnya langkah prediksi. Model "
            "produksi menggunakan XGBoost di seluruh skala, dan dibandingkan secara konsisten terhadap "
            "baseline naive persistence untuk membuktikan nilai tambah nyata, bukan sekadar R2 tinggi "
            "akibat autokorelasi data."
        )

    st.markdown("<div style='height:16px'></div>", unsafe_allow_html=True)

    with card():
        card_header("Cakupan Data")
        coverage_df = pd.DataFrame([
            {"Klien": "Jamur Restu Bunda", "Jumlah Kumbung": 4, "Rentang Riwayat": "sekitar 174 hari"},
            {"Klien": "Bara Alam Sejahtera", "Jumlah Kumbung": 2, "Rentang Riwayat": "sekitar 79-80 hari"},
            {"Klien": "Subur Makmur Baru", "Jumlah Kumbung": 3, "Rentang Riwayat": "sekitar 31-33 hari"},
        ])
        st.dataframe(coverage_df, use_container_width=True, hide_index=True)

    st.markdown("<div style='height:16px'></div>", unsafe_allow_html=True)

    with card():
        card_header("Keterbatasan")
        st.markdown(
            """
            - Model harian untuk Subur Makmur Baru dilatih dengan sampel yang jauh lebih sedikit,
              sehingga hasilnya masih dianggap sementara sampai riwayat datanya lebih panjang.
            - Threshold saat ini bersifat statis per parameter, bukan per fase pertumbuhan atau varietas.
            - Prediksi CO2 memiliki error absolut yang lebih terasa di sekitar batas threshold dibanding
              suhu dan kelembapan.
            - Model belum bisa generalize ke lokasi/klien baru di luar tiga klien yang sudah ada, karena
              fitur lokasi bersifat spesifik (one-hot terhadap tiga klien saat ini).
            """
        )

    st.markdown("<div style='height:16px'></div>", unsafe_allow_html=True)

    with card():
        card_header("Tentang Dashboard Simulasi Ini")
        st.write(
            "Dashboard ini adalah simulasi berbasis Streamlit yang membaca data sensor secara live dari "
            "Google Sheets dan menjalankan model produksi (XGBoost) yang sudah dilatih pada notebook "
            "Forecast_Model1.ipynb. Versi produksi jangka panjang direncanakan berjalan di "
            "Vercel dan Hugging Face; dashboard ini digunakan untuk keperluan simulasi dan presentasi."
        )
        st.caption("Dikembangkan oleh tim Greenhouse Monitoring Fungi-Sense: Alisha, Nadia Nafista, Dayinta, Nurin.")