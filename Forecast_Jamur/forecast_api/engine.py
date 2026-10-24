"""
Inti forecasting: ambil riwayat device dari DB -> bangun fitur per skala ->
panggil model dari koleksi -> klasifikasi status -> simpan ke DB.
Dipanggil oleh scheduler (bukan per request user).
"""

import json
import os
from datetime import datetime

import pandas as pd

from . import db
from .config import (ACTIONS, ACTUATOR_HORIZONS, ACTUATOR_RULES, DEFAULT_THRESHOLDS, GBM_DIR, HISTORY_DAYS,
                     HORIZON_MINUTES, HORIZONS, PARAMS)
from .features import GBM_BUILDERS, catboost_features, resample, to_5min_grid

CATBOOST_SCALE = {"nowcast": "granular", "jam": "hourly", "harian": "daily"}


def load_thresholds():
    """configured_thresholds.json (per device) dari notebook, fallback ke
    threshold Skema ProSada."""
    path = os.path.join(GBM_DIR, "configured_thresholds.json")
    per_device = {}
    if os.path.exists(path):
        with open(path) as f:
            raw = json.load(f)
        per_device = {p: {int(k): v for k, v in d.items()} for p, d in raw.items()}
    return lambda param, device_id: per_device.get(param, {}).get(device_id, DEFAULT_THRESHOLDS[param])


def classify(value, t):
    """Return (status, arah). Arah 'tinggi'/'rendah' dipakai untuk memilih
    rekomendasi tindakan; None kalau Normal."""
    if value <= t["min_kritis"]:
        return "Kritis", "rendah"
    if value >= t["maks_kritis"]:
        return "Kritis", "tinggi"
    if value <= t["min_peringatan"]:
        return "Peringatan", "rendah"
    if value >= t["maks_peringatan"]:
        return "Peringatan", "tinggi"
    return "Normal", None


def evaluate(param, value, device_id, thresholds):
    status, arah = classify(value, thresholds(param, device_id))
    return status, ACTIONS.get((param, arah)) if arah else None


def _complete_buckets(grid5, freq):
    """Agregasi per jam/hari, buang bucket terakhir yang belum lengkap supaya
    fitur sama dengan saat training (bucket penuh)."""
    agg = resample(grid5, freq)
    if agg.empty:
        return agg
    last_tick = grid5["recorded_at"].iloc[-1]
    bucket_end = agg["recorded_at"].iloc[-1] + pd.Timedelta(freq) - pd.Timedelta("5min")
    return agg.iloc[:-1] if last_tick < bucket_end else agg


def run_device(device_id, registry, thresholds):
    raw = db.load_history(device_id, HISTORY_DAYS)
    if len(raw) < 2:
        return []
    frames = {"granular": to_5min_grid(raw)}
    frames["hourly"] = _complete_buckets(frames["granular"], "1h")
    frames["daily"] = _complete_buckets(frames["granular"], "1D")

    now = datetime.now().isoformat(timespec="seconds")
    cache, out = {}, []
    for horizon, (scale, _) in HORIZONS.items():
        for param in PARAMS:
            entry = registry.get(param, horizon)
            if entry is None:
                continue
            if entry["source"] == "gbm":
                key = ("gbm", entry["scale"])
                hist = frames[entry["scale"]]
                if key not in cache:
                    cache[key] = GBM_BUILDERS[entry["scale"]](hist, device_id, entry["feature_cols"]) if len(hist) else None
            else:
                key = ("catboost", entry["group"])
                hist = frames[CATBOOST_SCALE[entry["group"]]]
                if key not in cache:
                    cache[key] = catboost_features(hist, entry["group"], entry["feature_cols"]) if len(hist) else None
            X = cache[key]
            if X is None:  # riwayat belum cukup untuk skala ini
                continue
            anchor = hist["recorded_at"].iloc[-1]
            value = float(entry["model"].predict(X)[0])
            status, action = evaluate(param, value, device_id, thresholds)
            out.append({
                "device_id": device_id, "param": param, "horizon": horizon,
                "anchor_time": anchor.isoformat(sep=" "),
                "target_time": (anchor + pd.Timedelta(minutes=HORIZON_MINUTES[horizon])).isoformat(sep=" "),
                "value": round(value, 2), "status": status, "action": action,
                "model_source": entry["source"], "created_at": now,
            })
    if out:
        db.save_forecasts(out)
    return out


PARAM_LABEL = {"temperature": ("Suhu", "°C"), "humidity": ("Kelembapan", "%"), "carbondioxide": ("CO2", " ppm")}
SEVERITY = {"Normal": 0, "Peringatan": 1, "Kritis": 2}


def recommend_actuators(reading, forecasts, thresholds):
    """Rekomendasi Exhaust Fan & Water Sprayer untuk satu device.

    Per parameter dipakai kondisi aktual; kalau aktual Normal, dipakai forecast
    terdekat (<= 30 menit) yang keluar dari rentang normal (aksi dini).
    Saran yang bertentangan (mis. suhu rendah -> fan OFF, CO2 tinggi -> fan ON)
    ditandai KONFLIK supaya diputuskan operator.
    """
    device_id = reading["device_id"]
    votes = {"fan": [], "sprayer": []}
    by_param = {}
    for f in forecasts:
        if f["horizon"] in ACTUATOR_HORIZONS:
            by_param.setdefault(f["param"], []).append(f)
    for param in PARAMS:
        t = thresholds(param, device_id)
        label, unit = PARAM_LABEL[param]
        status, arah = classify(reading[param], t)
        source = f"Aktual {label} {reading[param]:.1f}{unit} ({status})"
        if arah is None:
            for f in sorted(by_param.get(param, []), key=lambda x: HORIZON_MINUTES[x["horizon"]]):
                status, arah = classify(f["value"], t)
                if arah:
                    source = f"Prediksi +{f['horizon']}: {label} {f['value']:.1f}{unit} ({status})"
                    break
        if arah is None:
            continue
        for device, state in ACTUATOR_RULES.get((param, arah), {}).items():
            votes[device].append({"state": state, "param": param, "status": status,
                                  "reason": source, "action": ACTIONS[(param, arah)],
                                  "early": source.startswith("Prediksi")})
    out = {}
    for device, vs in votes.items():
        states = {v["state"] for v in vs}
        state = "TETAP" if not vs else "KONFLIK" if len(states) > 1 else states.pop()
        level = max((SEVERITY[v["status"]] for v in vs), default=0)
        out[device] = {"state": state, "level": [k for k, s in SEVERITY.items() if s == level][0],
                       "reasons": sorted(vs, key=lambda v: -SEVERITY[v["status"]])}
    return out
