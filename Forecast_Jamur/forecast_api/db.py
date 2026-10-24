"""
Penyimpanan SQLite sederhana. Cukup untuk 9 device x 288 baris/hari; kalau
nanti pindah ke Postgres, cukup ganti modul ini.
"""

import sqlite3
from contextlib import contextmanager

import pandas as pd

from .config import DB_PATH, PARAMS

SCHEMA = """
CREATE TABLE IF NOT EXISTS sensor_readings (
    device_id     INTEGER NOT NULL,
    recorded_at   TEXT    NOT NULL,
    temperature   REAL, humidity REAL, carbondioxide REAL,
    PRIMARY KEY (device_id, recorded_at)
);
-- Forecast terbaru per (device, param, horizon): yang dibaca dashboard
CREATE TABLE IF NOT EXISTS forecasts (
    device_id INTEGER, param TEXT, horizon TEXT,
    anchor_time TEXT, target_time TEXT, value REAL,
    status TEXT, action TEXT, model_source TEXT, created_at TEXT,
    PRIMARY KEY (device_id, param, horizon)
);
-- Log semua forecast: untuk membandingkan prediksi vs aktual di kemudian hari
CREATE TABLE IF NOT EXISTS forecast_log (
    device_id INTEGER, param TEXT, horizon TEXT,
    anchor_time TEXT, target_time TEXT, value REAL, model_source TEXT,
    UNIQUE (device_id, param, horizon, anchor_time)
);
"""


@contextmanager
def connect():
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init():
    with connect() as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript(SCHEMA)


def insert_readings(rows):
    with connect() as c:
        c.executemany(
            "INSERT OR REPLACE INTO sensor_readings VALUES (?, ?, ?, ?, ?)",
            [(r["device_id"], r["recorded_at"], r["temperature"], r["humidity"], r["carbondioxide"]) for r in rows],
        )


def load_history(device_id, days):
    with connect() as c:
        last = c.execute("SELECT MAX(recorded_at) FROM sensor_readings WHERE device_id = ?", (device_id,)).fetchone()[0]
        if last is None:
            return pd.DataFrame(columns=["recorded_at"] + PARAMS)
        since = (pd.Timestamp(last) - pd.Timedelta(days=days)).isoformat(sep=" ")
        df = pd.read_sql_query(
            "SELECT recorded_at, temperature, humidity, carbondioxide FROM sensor_readings "
            "WHERE device_id = ? AND recorded_at >= ? ORDER BY recorded_at",
            c, params=(device_id, since),
        )
    df["recorded_at"] = pd.to_datetime(df["recorded_at"])
    return df


def latest_readings():
    with connect() as c:
        rows = c.execute(
            "SELECT s.* FROM sensor_readings s JOIN ("
            "  SELECT device_id, MAX(recorded_at) AS m FROM sensor_readings GROUP BY device_id"
            ") t ON s.device_id = t.device_id AND s.recorded_at = t.m"
        ).fetchall()
    return [dict(r) for r in rows]


def readings_between(device_id, since):
    with connect() as c:
        rows = c.execute(
            "SELECT * FROM sensor_readings WHERE device_id = ? AND recorded_at >= ? ORDER BY recorded_at",
            (device_id, since),
        ).fetchall()
    return [dict(r) for r in rows]


def dataset_progress(period_days):
    """Jumlah baris per device, total dan pada periode pengumpulan berjalan.
    Periode dihitung bergulir tiap `period_days` sejak data pertama device."""
    period = pd.Timedelta(days=period_days)
    out = []
    with connect() as c:
        stats = c.execute(
            "SELECT device_id, MIN(recorded_at) AS first, MAX(recorded_at) AS last, COUNT(*) AS n "
            "FROM sensor_readings GROUP BY device_id ORDER BY device_id"
        ).fetchall()
        for r in stats:
            first, last = pd.Timestamp(r["first"]), pd.Timestamp(r["last"])
            start = first + period * ((last - first) // period)
            n_period = c.execute(
                "SELECT COUNT(*) FROM sensor_readings WHERE device_id = ? AND recorded_at >= ?",
                (r["device_id"], start.isoformat(sep=" ")),
            ).fetchone()[0]
            out.append({"device_id": r["device_id"], "rows": r["n"], "period_rows": n_period,
                        "period_start": start.isoformat(sep=" "), "last": r["last"]})
    return out


def save_forecasts(rows):
    with connect() as c:
        c.executemany(
            "INSERT OR REPLACE INTO forecasts VALUES (:device_id, :param, :horizon, :anchor_time, :target_time, "
            ":value, :status, :action, :model_source, :created_at)", rows)
        c.executemany(
            "INSERT OR IGNORE INTO forecast_log VALUES (:device_id, :param, :horizon, :anchor_time, :target_time, "
            ":value, :model_source)", rows)


def get_forecasts(device_id=None, param=None, horizon=None):
    q, args = "SELECT * FROM forecasts WHERE 1=1", []
    for col, val in (("device_id", device_id), ("param", param), ("horizon", horizon)):
        if val is not None:
            q += f" AND {col} = ?"
            args.append(val)
    with connect() as c:
        return [dict(r) for r in c.execute(q + " ORDER BY device_id, param, target_time", args).fetchall()]
