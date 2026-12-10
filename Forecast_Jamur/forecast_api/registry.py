"""
Koleksi model: satu entri per (parameter, horizon). Sumber yang dipakai
mengikuti MODEL_CHOICE; kalau file sumber terpilih tidak ada, otomatis jatuh
ke sumber lain (dan dicatat sebagai fallback) supaya API tetap jalan.
"""

import json
import os
import pickle

import joblib

from .config import GBM_DIR, CATBOOST_DIR, CATBOOST_LABEL, HORIZONS, MODEL_CHOICE, PARAMS

GBM_SUFFIX = {"granular": "m", "hourly": "h", "daily": "d"}
GBM_FEATURE_FILE = {"granular": "feature_columns_granular.json",
                    "hourly": "feature_columns_hourly.json",
                    "daily": "feature_columns_daily.json"}


def _read_json(path):
    if not os.path.exists(path):
        return None
    with open(path) as f:
        return json.load(f)


def _load_gbm(param, horizon):
    scale, value = HORIZONS[horizon]
    name = f"production_{param}_{value}{GBM_SUFFIX[scale]}.pkl"
    path = os.path.join(GBM_DIR, "latest", name)
    if not os.path.exists(path):  # GBM_DIR menunjuk langsung ke folder output notebook
        path = os.path.join(GBM_DIR, "models", "latest", name)
    cols = _read_json(os.path.join(GBM_DIR, GBM_FEATURE_FILE[scale]))
    if not os.path.exists(path) or cols is None:
        return None
    return {"source": "gbm", "scale": scale, "model": joblib.load(path), "feature_cols": cols, "file": path}


def _load_catboost(param, horizon):
    group, label = CATBOOST_LABEL[horizon]
    path = os.path.join(CATBOOST_DIR, group, f"{param}_{label}_catboost.pkl")
    cols = _read_json(os.path.join(CATBOOST_DIR, group, "feature_cols.json"))
    if not os.path.exists(path) or cols is None:
        return None
    with open(path, "rb") as f:
        model = pickle.load(f)
    return {"source": "catboost", "group": group, "model": model, "feature_cols": cols, "file": path}


LOADERS = {"gbm": _load_gbm, "catboost": _load_catboost}


class ModelRegistry:
    def __init__(self):
        self.entries = {}
        self.missing = []
        self.errors = []

    def load(self):
        entries, missing, errors = {}, [], []
        for param in PARAMS:
            for horizon in HORIZONS:
                chosen = MODEL_CHOICE.get((param, horizon), "gbm")
                order = [chosen] + [s for s in LOADERS if s != chosen]
                for source in order:
                    try:
                        entry = LOADERS[source](param, horizon)
                    except Exception as exc:  # file rusak / versi library beda
                        errors.append(f"{param}/{horizon}/{source}: {exc}")
                        entry = None
                    if entry is not None:
                        entry["fallback"] = source != chosen
                        entries[(param, horizon)] = entry
                        break
                else:
                    missing.append(f"{param}/{horizon}")
        self.entries, self.missing, self.errors = entries, missing, errors
        return self

    def get(self, param, horizon):
        return self.entries.get((param, horizon))

    def summary(self):
        return {
            "loaded": [
                {"param": p, "horizon": h, "source": e["source"], "fallback": e["fallback"],
                 "algorithm": type(e["model"]).__name__, "file": e["file"]}
                for (p, h), e in sorted(self.entries.items())
            ],
            "missing": self.missing,
            "errors": self.errors,
        }
