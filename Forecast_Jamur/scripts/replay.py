"""
Simulator data IoT: memutar ulang CSV sensor ke POST /ingest, seolah-olah
9 device ESP32 mengirim data tiap 5 menit. Format payload sama persis dengan
yang nanti dikirim device asli, jadi saat device sudah live, script ini
tinggal dimatikan tanpa mengubah API maupun dashboard.

Alur:
  1. Warm-up : kirim riwayat N hari pertama sekaligus (bulk) supaya fitur lag
               jam/hari (sampai 14 hari ke belakang) sudah terisi.
  2. Replay  : kirim data per "tick" 5 menit (semua device yang punya data di
               tick itu dalam satu batch), jeda --interval detik antar tick.

Contoh:
    # Real-time (1 tick per 5 menit)
    python scripts/replay.py
    # Dipercepat untuk demo (1 tick per 2 detik)
    python scripts/replay.py --interval 2
    # Hanya 2 device, 100 tick saja
    python scripts/replay.py --interval 1 --devices 1 4 --max-ticks 100
    # Melanjutkan replay yang terhenti (riwayat sudah ada di database)
    python scripts/replay.py --interval 2 --start "2026-07-26 16:55" --no-warmup
"""

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request

import pandas as pd

DEFAULT_CSV = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "data-1785322750352.csv")

PARAMS = ["temperature", "humidity", "carbondioxide"]


def post(url, payload, retries=30):
    """Kirim JSON; tunggu sampai ±1 menit bila API sedang restart."""
    data = json.dumps(payload).encode()
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=60) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as exc:
            sys.exit(f"API menolak data ({exc.code}): {exc.read().decode()[:300]}")
        except urllib.error.URLError as exc:
            if attempt == retries - 1:
                sys.exit(f"Tidak bisa menghubungi API di {url}: {exc.reason}")
            if attempt == 0:
                print(f"API belum merespons ({exc.reason}), mencoba ulang...")
            time.sleep(2)


def to_payload(df):
    out = df[["device_id", "recorded_at"] + PARAMS].copy()
    out["recorded_at"] = out["recorded_at"].dt.strftime("%Y-%m-%d %H:%M:%S")
    return out.to_dict("records")


def load_csv(path, devices):
    df = pd.read_csv(path)
    df.columns = [c.strip().lower() for c in df.columns]
    df["recorded_at"] = pd.to_datetime(df["recorded_at"], format="mixed")
    df = df.dropna(subset=["device_id", "recorded_at"] + PARAMS)
    df["device_id"] = df["device_id"].astype(int)
    if devices:
        df = df[df["device_id"].isin(devices)]
    df = df.sort_values("recorded_at").reset_index(drop=True)
    df["tick"] = df["recorded_at"].dt.floor("5min")
    return df


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv", default=DEFAULT_CSV, help="default: data/data-1785322750352.csv")
    ap.add_argument("--api", default="http://localhost:8000")
    ap.add_argument("--interval", type=float, default=300, help="detik antar tick (300 = real-time)")
    ap.add_argument("--warmup-days", type=float, default=22, help="riwayat minimum tiap device yang dikirim sekaligus di awal")
    ap.add_argument("--start", help="mulai replay dari waktu ini (override --warmup-days)")
    ap.add_argument("--no-warmup", action="store_true",
                    help="lewati pengiriman riwayat (pakai bila melanjutkan replay; data lama sudah ada di DB)")
    ap.add_argument("--devices", type=int, nargs="*")
    ap.add_argument("--max-ticks", type=int)
    ap.add_argument("--batch-size", type=int, default=5000)
    args = ap.parse_args()

    api = args.api.rstrip("/")
    df = load_csv(args.csv, args.devices)
    if df.empty:
        sys.exit("CSV kosong setelah filter.")
    # Default: mulai setelah device yang datanya paling baru pun sudah punya
    # riwayat --warmup-days (Subur Makmur Baru baru mulai 2026-06-27).
    latest_first = df.groupby("device_id")["tick"].min().max()
    start = pd.Timestamp(args.start) if args.start else latest_first + pd.Timedelta(days=args.warmup_days)

    warm = df[df["tick"] < start]
    if len(warm) and not args.no_warmup:
        print(f"Warm-up: {len(warm):,} baris ({warm['tick'].min()} s/d {warm['tick'].max()})")
        for i in range(0, len(warm), args.batch_size):
            post(f"{api}/ingest", to_payload(warm.iloc[i:i + args.batch_size]))
        print("Memicu forecast awal:", post(f"{api}/forecast/run", {}))

    live = df[df["tick"] >= start]
    ticks = live.groupby("tick")
    total = min(ticks.ngroups, args.max_ticks or ticks.ngroups)
    print(f"Replay {total:,} tick mulai {start}, jeda {args.interval}s/tick. Ctrl+C untuk berhenti.")
    try:
        for n, (tick, batch) in enumerate(ticks, 1):
            if n > total:
                break
            t0 = time.monotonic()
            post(f"{api}/ingest", to_payload(batch))
            print(f"[{n}/{total}] {tick}  {len(batch)} reading  device={sorted(batch['device_id'].unique().tolist())}")
            time.sleep(max(0.0, args.interval - (time.monotonic() - t0)))
    except KeyboardInterrupt:
        print("\nDihentikan.")


if __name__ == "__main__":
    main()
