"""
Catatan perkembangan otomatis dari data dashboard: sumber dokumen untuk
retrieval Fungi-Sense Assistant (pengganti dokumen SOP).

Dua jenis catatan per kumbung, disimpan di tabel monitor_docs (fungisense.db):
  - "harian"   : ringkasan satu hari (rata-rata/min/maks, % waktu per status,
                 perubahan vs hari sebelumnya, rekomendasi aktuator, akurasi forecast)
  - "kejadian" : periode parameter keluar dari rentang normal (mulai, selesai,
                 durasi, puncak, tindakan yang disarankan)

Catatan dibangun ulang mulai dari hari terakhir yang sudah tercatat, jadi
pembaruan berkala hanya memproses data baru. Pencarian memakai filter
metadata (kumbung, tanggal, jenis) + BM25 sederhana atas teks catatan.
"""

import json
from collections import Counter
from datetime import datetime

import pandas as pd

from forecast_api import db
from forecast_api.config import ACTIONS, ACTUATOR_RULES, DEVICE_MAP, PARAMS
from forecast_api.engine import classify

from . import bm25
from .calibration import DRY_RISK, TEMP_OPTIMAL

SCHEMA = """
CREATE TABLE IF NOT EXISTS monitor_docs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id INTEGER NOT NULL,
    date TEXT NOT NULL,          -- tanggal data (YYYY-MM-DD)
    kind TEXT NOT NULL,          -- harian | kejadian
    title TEXT NOT NULL,
    text TEXT NOT NULL,
    start_time TEXT, end_time TEXT,
    created_at TEXT,
    data TEXT                    -- JSON terstruktur untuk tampilan dashboard
);
CREATE INDEX IF NOT EXISTS idx_monitor_docs ON monitor_docs (device_id, date, kind);
"""

LABEL = {"temperature": ("Suhu", "°C", 1), "humidity": ("Kelembapan", "%", 1), "carbondioxide": ("CO2", " ppm", 0)}
DEVICE_LABEL = {"fan": "Exhaust Fan", "sprayer": "Water Sprayer"}
PARAM_WORDS = {"temperature": {"suhu", "temperature", "temperatur", "panas", "dingin"},
               "humidity": {"kelembapan", "kelembaban", "humidity", "lembap", "lembab"},
               "carbondioxide": {"co2", "co₂", "karbondioksida", "carbondioxide"}}
MERGE_GAP = pd.Timedelta("15min")   # dua periode tidak normal yang terpisah <= 15 menit digabung


def init():
    with db.connect() as c:
        c.executescript(SCHEMA)
        cols = {r[1] for r in c.execute("PRAGMA table_info(monitor_docs)")}
        if "data" not in cols:  # database lama: tambah kolom data
            c.execute("ALTER TABLE monitor_docs ADD COLUMN data TEXT")


def _fmt(v, p, extra=0):
    return f"{v:.{LABEL[p][2] + extra}f}{LABEL[p][1]}"


def _dur(td):
    m = int(round(td.total_seconds() / 60))
    return f"{m // 60} jam {m % 60} menit" if m >= 60 else f"{m} menit"


def _load(device_id, since):
    with db.connect() as c:
        df = pd.read_sql_query(
            "SELECT recorded_at, temperature, humidity, carbondioxide FROM sensor_readings "
            "WHERE device_id = ? AND recorded_at >= ? ORDER BY recorded_at", c, params=(device_id, since))
        fc = pd.read_sql_query(
            "SELECT param, horizon, target_time, value FROM forecast_log "
            "WHERE device_id = ? AND horizon IN ('30m', '1h') AND target_time >= ?", c, params=(device_id, since))
    df["recorded_at"] = pd.to_datetime(df["recorded_at"]).dt.round("5min")
    df = df.groupby("recorded_at")[PARAMS].mean().reset_index()
    fc["target_time"] = pd.to_datetime(fc["target_time"])
    return df, fc


def _events(df, device_id, thresholds):
    """Periode non-Normal per parameter: list dict (param, arah, level, start, end, peak)."""
    out = []
    for p in PARAMS:
        t = thresholds(p, device_id)
        st = df[p].map(lambda v: classify(v, t))
        cur = None
        for ts, v, (status, arah) in zip(df["recorded_at"], df[p], st):
            if arah is None:
                continue
            if cur and cur["arah"] == arah and ts - cur["end"] <= MERGE_GAP:
                cur["end"] = ts
                if status == "Kritis":
                    cur["level"] = "Kritis"
                cur["peak"] = max(cur["peak"], v) if arah == "tinggi" else min(cur["peak"], v)
            else:
                cur = {"param": p, "arah": arah, "level": status, "start": ts, "end": ts, "peak": v}
                out.append(cur)
    return out


def _accuracy(day_df, day_fc):
    """MAE forecast +30 menit (vs data 5 menit) & +1 jam (vs rata-rata per jam) untuk satu hari."""
    res = {}
    if day_fc.empty or day_df.empty:
        return res
    actual5 = day_df.set_index("recorded_at")
    hourly = actual5[PARAMS].resample("1h").mean()
    for (p, h), g in day_fc.groupby(["param", "horizon"]):
        ref = actual5[p] if h == "30m" else hourly[p]
        joined = g.set_index("target_time")["value"].to_frame().join(ref.rename("actual"), how="inner").dropna()
        if len(joined):
            res[(p, h)] = (float((joined["value"] - joined["actual"]).abs().mean()), len(joined))
    return res


def _daily_doc(name, date, day, prev, events, acc, thresholds, device_id, last_ts):
    """Return (teks ringkas untuk retrieval, data terstruktur untuk tampilan dashboard)."""
    complete = len(day) >= 280
    data = {"partial": not complete, "until": f"{last_ts:%H:%M}", "n": len(day), "params": {}}
    head = f"Ringkasan {date} · {name}" + ("" if complete else f" (sementara s.d. {last_ts:%H:%M})")
    lines = [head]
    for p in PARAMS:
        t = thresholds(p, device_id)
        st = day[p].map(lambda v: classify(v, t)[0]).value_counts(normalize=True) * 100
        # Status 0% tidak ditulis supaya kata "Kritis"/"Peringatan" hanya muncul bila terjadi;
        # porsi sangat kecil ditulis "<1%" (bukan dibulatkan hilang)
        share = {k: round(float(st[k]), 1) for k in ("Normal", "Peringatan", "Kritis") if st.get(k, 0) > 0}
        diff = float(day[p].mean() - prev[p].mean()) if prev is not None and len(prev) else None
        d = LABEL[p][2]
        data["params"][p] = {"mean": round(float(day[p].mean()), d + 1), "min": round(float(day[p].min()), d),
                             "max": round(float(day[p].max()), d), "share": share,
                             "diff": None if diff is None else round(diff, d + 1)}
        line = (f"{LABEL[p][0]} {_fmt(day[p].mean(), p)} ({day[p].min():.{d}f}–{_fmt(day[p].max(), p)}) · "
                + ", ".join(f"{k} {'<1' if v < 1 else round(v)}%" for k, v in share.items()))
        if diff is not None:
            line += (" · ≈ kemarin" if round(abs(diff), d) == 0 else
                     f" · {'naik' if diff > 0 else 'turun'} {_fmt(abs(diff), p)} vs kemarin")
        lines.append(line)
    opt = round(float(day["temperature"].between(*TEMP_OPTIMAL).mean() * 100))
    dry = int(((day["temperature"] > DRY_RISK[0]) & (day["humidity"] < DRY_RISK[1])).sum())
    data.update(optimal_pct=opt, dry_points=dry)
    lines.append(f"Suhu optimal tiram {TEMP_OPTIMAL[0]}–{TEMP_OPTIMAL[1]}°C: {opt}% waktu"
                 + (f" · risiko baglog kering {dry} titik" if dry else ""))
    per = Counter(f"{LABEL[e['param']][0].lower()} terlalu {e['arah']} ({e['level']})" for e in events)
    acts = Counter()
    for e in events:
        for dev, state in ACTUATOR_RULES.get((e["param"], e["arah"]), {}).items():
            acts[f"{DEVICE_LABEL[dev]} {'nyalakan' if state == 'ON' else 'matikan'}"] += 1
    data.update(events=dict(per), actions=dict(acts))
    lines.append("Kejadian: " + (", ".join(f"{k} {v}×" for k, v in per.items()) +
                                 " → " + ", ".join(f"{k} {v}×" for k, v in acts.items()) if events else "tidak ada"))
    if acc:
        data["mae"] = {f"{p}|{h}": round(m, LABEL[p][2] + 2) for (p, h), (m, n) in acc.items()}
        lines.append("Akurasi forecast (MAE): " + " · ".join(
            f"+{h} " + ", ".join(f"{LABEL[p][0].lower()} {_fmt(acc[(p, h)][0], p, 1)}" for p in PARAMS if (p, h) in acc)
            for h in ("30m", "1h") if any(k[1] == h for k in acc)))
    return "\n".join(lines), data


def _event_doc(name, e, ongoing):
    lab = LABEL[e["param"]][0]
    dur = _dur(e["end"] - e["start"] + pd.Timedelta("5min"))
    extreme = "puncak" if e["arah"] == "tinggi" else "terendah"
    text = (f"Kejadian {e['start']:%Y-%m-%d %H:%M}–{e['end']:%H:%M} · {name} · {lab} terlalu {e['arah']} "
            f"({e['level']}) · {dur}{' (masih berlangsung)' if ongoing else ''} · {extreme} {_fmt(e['peak'], e['param'])}\n"
            f"Rekomendasi: {ACTIONS[(e['param'], e['arah'])]}")
    data = {"param": e["param"], "arah": e["arah"], "level": e["level"], "start": f"{e['start']:%H:%M}",
            "end": f"{e['end']:%H:%M}", "duration": dur, "ongoing": ongoing, "extreme": extreme,
            "peak": _fmt(e["peak"], e["param"]), "action": ACTIONS[(e["param"], e["arah"])]}
    return f"{lab} {e['level']} terlalu {e['arah']} {e['start']:%H:%M}", text, data


def build_device(device_id, thresholds, full=False):
    """Bangun ulang catatan device mulai dari tanggal catatan terakhir (atau semua bila full)."""
    with db.connect() as c:
        last = None if full else c.execute(
            "SELECT MAX(date) FROM monitor_docs WHERE device_id = ? AND kind = 'harian'", (device_id,)).fetchone()[0]
    since_day = pd.Timestamp(last) if last else pd.Timestamp("1900-01-01")
    df, fc = _load(device_id, (since_day - pd.Timedelta(days=1)).isoformat(sep=" "))
    if df.empty:
        return 0
    name = DEVICE_MAP[device_id]
    last_ts = df["recorded_at"].iloc[-1]
    df["date"] = df["recorded_at"].dt.normalize()
    events = [e for e in _events(df[df["date"] >= since_day - pd.Timedelta(days=1)], device_id, thresholds)
              if e["start"] >= since_day]
    days = sorted(d for d in df["date"].unique() if d >= since_day)
    now = datetime.now().isoformat(timespec="seconds")
    rows = []
    for d in days:
        day = df[df["date"] == d]
        prev = df[df["date"] == d - pd.Timedelta(days=1)]
        ev = [e for e in events if e["start"].normalize() == d]
        acc = _accuracy(day, fc[fc["target_time"].dt.normalize() == d])
        ds = pd.Timestamp(d).strftime("%Y-%m-%d")
        text, data = _daily_doc(name, ds, day, prev, ev, acc, thresholds, device_id, last_ts)
        rows.append((device_id, ds, "harian", f"Ringkasan {ds}", text,
                     day["recorded_at"].iloc[0].isoformat(sep=" "), day["recorded_at"].iloc[-1].isoformat(sep=" "), now,
                     json.dumps(data)))
        for e in ev:
            title, text, data = _event_doc(name, e, ongoing=e["end"] == last_ts)
            rows.append((device_id, ds, "kejadian", title, text,
                         e["start"].isoformat(sep=" "), e["end"].isoformat(sep=" "), now, json.dumps(data)))
    with db.connect() as c:
        c.execute("DELETE FROM monitor_docs WHERE device_id = ? AND date >= ?",
                  (device_id, since_day.strftime("%Y-%m-%d")))
        c.executemany("INSERT INTO monitor_docs (device_id, date, kind, title, text, start_time, end_time, created_at, "
                      "data) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
    return len(rows)


def build(device_ids, thresholds, full=False):
    return {d: build_device(d, thresholds, full) for d in device_ids}


# --- Retrieval -------------------------------------------------------------------



def search(query=None, device_id=None, date_from=None, date_to=None, kind=None, limit=8):
    """Filter metadata lalu urutkan dengan BM25 (bila ada query) atau tanggal terbaru."""
    q, args = "SELECT * FROM monitor_docs WHERE 1=1", []
    for col, op, val in (("device_id", "=", device_id), ("date", ">=", date_from),
                         ("date", "<=", date_to), ("kind", "=", kind)):
        if val is not None:
            q += f" AND {col} {op} ?"
            args.append(val)
    with db.connect() as c:
        docs = [dict(r) for r in c.execute(q + " ORDER BY date DESC, start_time DESC", args).fetchall()]
    for d in docs:
        d["data"] = json.loads(d["data"]) if d.get("data") else None
    if not query or not docs:
        return docs[:limit]
    # Pertanyaan yang menyebut parameter tertentu hanya mengambil kejadian parameter itu
    qt = set(bm25.tokens(query))
    named = [LABEL[p][0] for p, words in PARAM_WORDS.items() if qt & words]
    if named:
        docs = [d for d in docs if d["kind"] != "kejadian" or d["title"].split()[0] in named]
        if not docs:
            return []
    scored = [(sc, d) for sc, d in zip(bm25.scores(query, [d["text"] for d in docs]), docs) if sc > 0]
    if not scored:
        return []
    # Catatan sejenis skornya hampir sama; di antara yang relevan (>= 75% skor
    # tertinggi) yang terbaru didahulukan, supaya "kapan terakhir" tepat.
    top = max(s for s, _ in scored)
    recent = lambda x: (x[1]["date"], x[1]["start_time"] or "")
    relevant = sorted((x for x in scored if x[0] >= .75 * top), key=recent, reverse=True)
    rest = sorted((x for x in scored if x[0] < .75 * top), key=lambda x: -x[0])
    return [d for _, d in (relevant + rest)[:limit]]
