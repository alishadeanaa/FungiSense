"""
Preprocessing & feature engineering untuk inference.

- Fitur "gbm" disalin dari app.py / Forecast_Model1 (build_*_features).
- Fitur "catboost" disalin dari Forecast_Model2 (build_features), diambil
  baris terakhirnya saja.
Kalau logika di notebook berubah, file ini WAJIB ikut diubah, kalau tidak
model akan menerima fitur yang tidak sama dengan saat training.
"""

import numpy as np
import pandas as pd

from .config import DEVICE_MAP, PARAMS

LAG_MINUTES = [5, 10, 15, 30, 60]
HOURLY_LAG_HOURS = [1, 2, 3, 6, 12, 24]
DAILY_LAG_DAYS = [1, 2, 3, 7]

CB_LAGS = {"nowcast": ([1, 2, 3, 6, 12], "_step5m"),
           "jam": ([1, 2, 3, 6, 12, 24], "_jam"),
           "harian": ([1, 2, 3, 7, 14], "_hari")}


# --- Preprocessing -----------------------------------------------------------

def to_5min_grid(raw, interp_limit=20):
    """Bulatkan ke grid 5 menit, rata-rata duplikat, isi celah pendek dengan
    interpolasi linear (sama seperti df_resampled di notebook)."""
    g = raw.copy()
    g["recorded_at"] = pd.to_datetime(g["recorded_at"]).dt.round("5min")
    g = g.groupby("recorded_at")[PARAMS].mean().sort_index()
    g = g.reindex(pd.date_range(g.index.min(), g.index.max(), freq="5min"))
    g[PARAMS] = g[PARAMS].interpolate(method="linear", limit=interp_limit, limit_direction="both")
    return g.dropna().rename_axis("recorded_at").reset_index()


def resample(grid5, freq):
    agg = grid5.set_index("recorded_at")[PARAMS].resample(freq).mean().dropna()
    return agg.reset_index()


def _align(row, feature_cols):
    df = pd.DataFrame([row])
    for col in feature_cols:
        if col not in df.columns:
            df[col] = 0
    return df[feature_cols]


def _loc_onehot(row, device_id, feature_cols):
    for c in feature_cols:
        if c.startswith("loc_"):
            row[c] = 1 if c == f"loc_{DEVICE_MAP[device_id]}" else 0


# --- Fitur GBM (XGBoost / LightGBM) -------------------------------------------

def gbm_granular(h, device_id, feature_cols):
    h = h.reset_index(drop=True)
    latest = h.iloc[-1]
    t = latest["recorded_at"]
    hour_float = t.hour + t.minute / 60
    row = {"hour_sin": np.sin(2 * np.pi * hour_float / 24), "hour_cos": np.cos(2 * np.pi * hour_float / 24),
           "dow_sin": np.sin(2 * np.pi * t.dayofweek / 7), "dow_cos": np.cos(2 * np.pi * t.dayofweek / 7)}
    for p in PARAMS:
        row[p] = latest[p]
        for lag_m in LAG_MINUTES:
            idx = len(h) - 1 - lag_m // 5
            row[f"{p}_lag{lag_m}m"] = h[p].iloc[idx] if idx >= 0 else latest[p]
        last6 = h[p].iloc[-7:-1] if len(h) >= 7 else h[p].iloc[:-1]
        row[f"{p}_roll_mean_30m"] = last6.mean() if len(last6) else latest[p]
        row[f"{p}_roll_std_30m"] = last6.std() if len(last6) > 1 else 0.0
        row[f"{p}_diff_5m"] = latest[p] - h[p].iloc[-2] if len(h) >= 2 else 0.0
    _loc_onehot(row, device_id, feature_cols)
    return _align(row, feature_cols)


def gbm_hourly(h, device_id, feature_cols):
    h = h.reset_index(drop=True)
    latest = h.iloc[-1]
    t = latest["recorded_at"]
    row = {"hour_sin": np.sin(2 * np.pi * t.hour / 24), "hour_cos": np.cos(2 * np.pi * t.hour / 24),
           "dow_sin": np.sin(2 * np.pi * t.dayofweek / 7), "dow_cos": np.cos(2 * np.pi * t.dayofweek / 7)}
    for p in PARAMS:
        row[p] = latest[p]
        for lag in HOURLY_LAG_HOURS:
            idx = len(h) - 1 - lag
            row[f"{p}_lag{lag}h"] = h[p].iloc[idx] if idx >= 0 else latest[p]
        last6 = h[p].iloc[-7:-1] if len(h) >= 7 else h[p].iloc[:-1]
        row[f"{p}_roll_mean_6h"] = last6.mean() if len(last6) else latest[p]
        row[f"{p}_roll_std_6h"] = last6.std() if len(last6) > 1 else 0.0
    _loc_onehot(row, device_id, feature_cols)
    return _align(row, feature_cols)


def gbm_daily(h, device_id, feature_cols):
    h = h.reset_index(drop=True)
    latest = h.iloc[-1]
    t = latest["recorded_at"]
    row = {"dow_sin": np.sin(2 * np.pi * t.dayofweek / 7), "dow_cos": np.cos(2 * np.pi * t.dayofweek / 7)}
    for p in PARAMS:
        row[p] = latest[p]
        for lag in DAILY_LAG_DAYS:
            idx = len(h) - 1 - lag
            row[f"{p}_lag{lag}d"] = h[p].iloc[idx] if idx >= 0 else latest[p]
        last3 = h[p].iloc[-4:-1] if len(h) >= 4 else h[p].iloc[:-1]
        row[f"{p}_roll_mean_3d"] = last3.mean() if len(last3) else latest[p]
    _loc_onehot(row, device_id, feature_cols)
    return _align(row, feature_cols)


GBM_BUILDERS = {"granular": gbm_granular, "hourly": gbm_hourly, "daily": gbm_daily}


# --- Fitur CatBoost -------------------------------------------------------------

def catboost_frame(h, group):
    """Port build_features() Forecast_Model2 untuk satu device (semua baris).
    Dipakai juga oleh train_models.py supaya fitur training = fitur inference."""
    lags, satuan = CB_LAGS[group]
    df = h.sort_values("recorded_at").copy()
    window = max(min(lags[-1], 6), 2)
    for p in PARAMS:
        for lag in lags:
            df[f"{p}_lag_{lag}{satuan}"] = df[p].shift(lag)
        df[f"{p}_rolling_mean"] = df[p].shift(1).rolling(window, min_periods=2).mean()
        df[f"{p}_rolling_std"] = df[p].shift(1).rolling(window, min_periods=2).std()
    t = df["recorded_at"]
    df["hour_sin"] = np.sin(2 * np.pi * t.dt.hour / 24)
    df["hour_cos"] = np.cos(2 * np.pi * t.dt.hour / 24)
    df["dow_sin"] = np.sin(2 * np.pi * t.dt.dayofweek / 7)
    df["dow_cos"] = np.cos(2 * np.pi * t.dt.dayofweek / 7)
    return df


def catboost_feature_cols(group):
    lags, satuan = CB_LAGS[group]
    cols = []
    for p in PARAMS:
        cols += [f"{p}_lag_{lag}{satuan}" for lag in lags] + [f"{p}_rolling_mean", f"{p}_rolling_std"]
    return cols + ["hour_sin", "hour_cos", "dow_sin", "dow_cos"]


def catboost_features(h, group, feature_cols):
    """Baris fitur terakhir untuk inference, atau None kalau masih ada NaN
    (riwayat belum cukup)."""
    last = catboost_frame(h, group).iloc[[-1]][feature_cols]
    return None if last.isna().any(axis=1).iloc[0] else last
