"""
Kalibrasi panduan budidaya (knowledge/budidaya-jamur-tiram.pdf) dengan aturan
dan data dashboard.

1. Aturan: membandingkan angka/anjuran di PDF dengan threshold & aturan
   aktuator dashboard (diambil dari config, jadi ikut berubah bila threshold diubah).
2. Data: seberapa sering kondisi tiap kumbung berada di rentang optimal PDF.

Hasilnya ditulis ke knowledge/kalibrasi_pdf_dashboard.md (ikut di-ingest sebagai
knowledge) dan disajikan di endpoint /calibration. Threshold dashboard TIDAK
diubah: angka itu ditetapkan admin; panduan PDF dipakai sebagai target optimal.
"""

import os
from datetime import datetime

import pandas as pd

from forecast_api import db
from forecast_api.config import ACTUATOR_RULES, DEFAULT_THRESHOLDS, DEVICE_MAP

from .knowledge import KNOWLEDGE_DIR

PDF = "Budidaya Jamur Tiram (PDF)"
# Angka dari PDF (halaman disebut untuk sitasi)
TEMP_OPTIMAL = (25, 26)          # hal. 5: "Tiram tumbuh optimal pada suhu 25 - 26°C"
HUMIDITY_IDEAL = (80, 90)        # hal. 1 & 5: "kelembapan 80 - 90%"
DRY_RISK = (28, 70)              # hal. 10: "suhu lebih dari 28°C dan kelembaban kurang dari 70%" -> baglog kering
OUTPUT = os.path.join(KNOWLEDGE_DIR, "kalibrasi_pdf_dashboard.md")


def rules():
    t, h = DEFAULT_THRESHOLDS["temperature"], DEFAULT_THRESHOLDS["humidity"]
    hum_hi = ACTUATOR_RULES.get(("humidity", "tinggi"), {})
    hum_lo = ACTUATOR_RULES.get(("humidity", "rendah"), {})
    temp_hi = ACTUATOR_RULES.get(("temperature", "tinggi"), {})
    same_h = (h["min_peringatan"], h["maks_peringatan"]) == HUMIDITY_IDEAL
    inside_t = t["min_peringatan"] <= TEMP_OPTIMAL[0] and TEMP_OPTIMAL[1] <= t["maks_peringatan"]
    dry_ok = t["maks_peringatan"] == DRY_RISK[0] and h["min_kritis"] == DRY_RISK[1]
    return [
        {"topik": "Kelembapan ideal", "pdf": f"{HUMIDITY_IDEAL[0]}–{HUMIDITY_IDEAL[1]}% (hal. 1, 5)",
         "dashboard": f"Normal {h['min_peringatan']}–{h['maks_peringatan']}%",
         "status": "Sesuai" if same_h else "Berbeda",
         "catatan": "Rentang ideal PDF sama dengan rentang Normal dashboard." if same_h else
                    "Rentang Normal dashboard berbeda dari ideal PDF; perlu ditinjau admin."},
        {"topik": "Suhu optimal", "pdf": f"{TEMP_OPTIMAL[0]}–{TEMP_OPTIMAL[1]}°C (hal. 5)",
         "dashboard": f"Normal {t['min_peringatan']}–{t['maks_peringatan']}°C",
         "status": "Sesuai" if inside_t else "Berbeda",
         "catatan": "Optimal PDF berada di dalam rentang Normal; dipakai sebagai target optimal yang lebih sempit "
                    "(Normal belum tentu optimal)." if inside_t else "Optimal PDF di luar rentang Normal dashboard."},
        {"topik": "Risiko baglog kering", "pdf": f"suhu > {DRY_RISK[0]}°C dan kelembapan < {DRY_RISK[1]}% (hal. 10)",
         "dashboard": f"Suhu > {t['maks_peringatan']}°C = Peringatan, kelembapan < {h['min_kritis']}% = Kritis",
         "status": "Sesuai" if dry_ok else "Berbeda",
         "catatan": "Batas risiko PDF sama dengan batas status dashboard; kondisi gabungan dihitung terpisah."},
        {"topik": "CO2", "pdf": "Kadar tinggi: tangkai panjang, tudung kecil; rendah: tudung besar (hal. 5)",
         "dashboard": "Normal 500–1000 ppm, Kritis > 1500 ppm",
         "status": "Pelengkap", "catatan": "PDF tidak memberi angka; menjelaskan dampak CO2 tinggi pada kualitas jamur."},
        {"topik": "Kelembapan berlebih", "pdf": "Tambah sirkulasi udara, hentikan penyiraman (hal. 9)",
         "dashboard": "Kelembapan tinggi: " + ", ".join(f"{'Exhaust Fan' if k == 'fan' else 'Water Sprayer'} {v}"
                                                        for k, v in hum_hi.items()),
         "status": "Sesuai" if hum_hi == {"fan": "ON", "sprayer": "OFF"} else "Berbeda",
         "catatan": "Juga memicu hama ulat bila dibiarkan (hal. 8–9)."},
        {"topik": "Kelembapan kurang / daerah panas",
         "pdf": "Penyiraman min. 3× sehari, tong air di kumbung, sirkulasi ditutup siang & dibuka malam (hal. 7)",
         "dashboard": "Kelembapan rendah: Water Sprayer " + hum_lo.get("sprayer", "-")
                      + "; suhu tinggi: Exhaust Fan " + temp_hi.get("fan", "-"),
         "status": "Sejalan", "catatan": "PDF menambah tindakan manual di luar aktuator."},
        {"topik": "Cahaya", "pdf": "± 40 lux merata / 10–15%, bukan sinar matahari langsung (hal. 5, 10)",
         "dashboard": "Tidak dipantau", "status": "Belum dipantau", "catatan": "Tidak ada sensor cahaya di perangkat IoT."},
    ]


def data_stats(days=7):
    """Statistik per kumbung untuk `days` hari data terakhir (waktu data, bukan jam dinding)."""
    t, out = DEFAULT_THRESHOLDS["temperature"], []
    with db.connect() as c:
        for dev, name in DEVICE_MAP.items():
            last = c.execute("SELECT MAX(recorded_at) FROM sensor_readings WHERE device_id = ?", (dev,)).fetchone()[0]
            if not last:
                continue
            since = (pd.Timestamp(last) - pd.Timedelta(days=days)).isoformat(sep=" ")
            df = pd.read_sql_query("SELECT temperature, humidity FROM sensor_readings WHERE device_id = ? "
                                   "AND recorded_at >= ?", c, params=(dev, since))
            temp, hum = df["temperature"], df["humidity"]
            mean = float(temp.mean())
            trend = ("lebih dingin dari optimal" if mean < TEMP_OPTIMAL[0]
                     else "lebih panas dari optimal" if mean > TEMP_OPTIMAL[1] else "di rentang optimal")
            out.append({
                "device_id": dev, "kumbung": name, "n": len(df), "sampai": last,
                "suhu_rata": round(mean, 2),
                "pct_suhu_optimal_pdf": round(float(temp.between(*TEMP_OPTIMAL).mean() * 100), 1),
                "pct_suhu_normal_dashboard": round(float(temp.between(t["min_peringatan"], t["maks_peringatan"]).mean() * 100), 1),
                "pct_kelembapan_ideal": round(float(hum.between(*HUMIDITY_IDEAL).mean() * 100), 1),
                "titik_risiko_kering": int(((temp > DRY_RISK[0]) & (hum < DRY_RISK[1])).sum()),
                "kecenderungan": trend,
            })
    return out


def to_markdown(r, stats, days):
    lines = [f"# Kalibrasi Panduan Budidaya Jamur Tiram dengan Dashboard Fungi-Sense",
             f"Dibuat otomatis {datetime.now():%Y-%m-%d %H:%M}. Sumber panduan: {PDF}. "
             "Threshold dashboard berasal dari Skema ProSada (ditetapkan admin) dan tidak diubah; "
             "angka PDF dipakai sebagai target optimal.", "",
             "## Perbandingan aturan", "",
             "| Topik | Panduan PDF | Dashboard | Status | Catatan |", "|---|---|---|---|---|"]
    lines += [f"| {x['topik']} | {x['pdf']} | {x['dashboard']} | {x['status']} | {x['catatan']} |" for x in r]
    lines += ["", f"## Kondisi kumbung dibanding panduan ({days} hari data terakhir)", "",
              "| Kumbung | Rata-rata suhu | Suhu optimal PDF 25–26°C | Suhu Normal dashboard | Kelembapan ideal 80–90% "
              "| Titik risiko baglog kering | Kecenderungan |", "|---|---|---|---|---|---|---|"]
    lines += [f"| {s['kumbung']} | {s['suhu_rata']}°C | {s['pct_suhu_optimal_pdf']}% | {s['pct_suhu_normal_dashboard']}% "
              f"| {s['pct_kelembapan_ideal']}% | {s['titik_risiko_kering']} | {s['kecenderungan']} |" for s in stats]
    lines += ["", "Catatan: kondisi bisa berstatus Normal di dashboard tetapi belum optimal menurut panduan "
              "(misalnya suhu 23°C: Normal, namun di bawah optimal 25–26°C)."]
    return "\n".join(lines) + "\n"


def build(days=7):
    r, stats = rules(), data_stats(days)
    with open(OUTPUT, "w", encoding="utf-8") as f:
        f.write(to_markdown(r, stats, days))
    return {"rules": r, "devices": stats, "days": days, "file": OUTPUT,
            "generated_at": datetime.now().isoformat(timespec="seconds")}
