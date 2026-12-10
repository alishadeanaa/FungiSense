"""
Tools data live untuk LLM. Implementasinya diberikan oleh forecast_api.main
(fungsi endpoint /status, /forecast, /actions) supaya tidak ada import silang
dan angka yang dijawab sama persis dengan yang tampil di dashboard.
"""

import json

from forecast_api.config import HORIZONS, PARAMS

from .knowledge import cite

SCHEMAS = [
    {"type": "function", "function": {
        "name": "get_status",
        "description": "Kondisi aktual terakhir (suhu, kelembapan, CO2) beserta status Normal/Peringatan/Kritis. "
                       "Untuk pertanyaan tentang 'kumbung mana', 'semua kumbung', atau perbandingan antar kumbung, "
                       "JANGAN isi device_id (hasilnya semua kumbung).",
        "parameters": {"type": "object", "properties": {
            "device_id": {"type": "integer", "description": "ID kumbung, lihat DAFTAR KUMBUNG"}}}}},
    {"type": "function", "function": {
        "name": "get_forecast",
        "description": "Hasil forecast terbaru untuk satu kumbung: nilai prediksi, waktu target, dan status.",
        "parameters": {"type": "object", "required": ["device_id"], "properties": {
            "device_id": {"type": "integer"},
            "param": {"type": "string", "enum": PARAMS},
            "horizon": {"type": "string", "enum": list(HORIZONS)}}}}},
    {"type": "function", "function": {
        "name": "get_actions",
        "description": "Rekomendasi Exhaust Fan & Water Sprayer (ON/OFF/TETAP/KONFLIK) beserta alasannya. "
                       "Untuk pertanyaan 'kumbung mana yang perlu tindakan' atau 'semua kumbung', JANGAN isi device_id "
                       "(hasilnya semua kumbung).",
        "parameters": {"type": "object", "properties": {"device_id": {"type": "integer"}}}}},
    {"type": "function", "function": {
        "name": "search_monitoring",
        "description": "Cari catatan perkembangan dari riwayat data dashboard: ringkasan harian (rata-rata, "
                       "min/maks, % waktu Normal/Peringatan/Kritis, perubahan vs hari sebelumnya, akurasi forecast) "
                       "dan kejadian keluar rentang normal (waktu, durasi, puncak, rekomendasi). Pakai untuk "
                       "pertanyaan tentang tren, riwayat, perkembangan, 'kapan terakhir', atau perbandingan hari. "
                       "Untuk 'kapan terakhir'/'pernah'/'berapa lama' pakai kind='kejadian'; untuk tren/perkembangan "
                       "pakai kind='harian'. Isi date_from/date_to HANYA bila pengguna menyebut periode.",
        "parameters": {"type": "object", "properties": {
            "query": {"type": "string", "description": "Kata kunci, mis. 'co2 kritis' atau 'suhu terlalu rendah'"},
            "device_id": {"type": "integer"},
            "date_from": {"type": "string", "description": "YYYY-MM-DD (tanggal data)"},
            "date_to": {"type": "string", "description": "YYYY-MM-DD (tanggal data)"},
            "kind": {"type": "string", "enum": ["harian", "kejadian"]},
            "limit": {"type": "integer", "description": "Jumlah catatan, maks 10"}}}}},
    {"type": "function", "function": {
        "name": "search_knowledge",
        "description": "Cari panduan budidaya jamur tiram (PDF) dan dokumen kalibrasi panduan × dashboard: "
                       "kondisi optimal, kumbung, baglog, penyiraman, panen, hama & penyakit, dampak CO2/suhu/kelembapan; "
                       "juga dokumen sensor feedback aktuator & MQTT: JSN-SR04T (tangki), YF-S201 (aliran sprayer), "
                       "ACS712 (arus fan), auto-refill, kerusakan sprayer/fan (FAULT_NO_FLOW, FAULT_NO_CURRENT) dan penanganannya. "
                       "Pakai untuk pertanyaan 'kenapa', 'bagaimana merawat', 'apa penyebab', kondisi ideal, atau alat rusak/sensor.",
        "parameters": {"type": "object", "required": ["query"], "properties": {
            "query": {"type": "string", "description": "Kata kunci, mis. 'suhu optimal', 'hama ulat kelembapan'"},
            "limit": {"type": "integer", "description": "Jumlah potongan, maks 6"}}}}},
]


def compact_status(rows):
    return [{"device_id": r["device_id"], "kumbung": r["name"], "waktu_data": r["recorded_at"],
             **{p: {"nilai": v["value"], "status": v["status"]} for p, v in r["params"].items()}} for r in rows]


def compact_forecast(rows):
    return [{"param": f["param"], "horizon": f["horizon"], "target": f["target_time"],
             "nilai": f["value"], "status": f["status"], "model": f["model_source"]} for f in rows]


def compact_actions(rows):
    def dev(a):
        return {"rekomendasi": a["state"], "level": a["level"],
                "alasan": [f"{r['state']}: {r['reason']}" + (" (aksi dini)" if r["early"] else "") for r in a["reasons"]]}
    return [{"device_id": r["device_id"], "kumbung": r["name"], "waktu_data": r["recorded_at"],
             "exhaust_fan": dev(r["fan"]), "water_sprayer": dev(r["sprayer"])} for r in rows]


def run(name, args, impl):
    """Jalankan tool, kembalikan JSON ringkas (hemat token)."""
    try:
        if name == "get_status":
            out = compact_status(impl["get_status"](args.get("device_id")))
        elif name == "get_forecast":
            if "device_id" not in args:
                return json.dumps({"error": "device_id wajib diisi"})
            out = compact_forecast(impl["get_forecast"](args["device_id"], args.get("param"), args.get("horizon")))
        elif name == "get_actions":
            out = compact_actions(impl["get_actions"](args.get("device_id")))
        elif name == "search_monitoring":
            docs = impl["search_monitoring"](args.get("query"), args.get("device_id"), args.get("date_from"),
                                             args.get("date_to"), args.get("kind"), min(int(args.get("limit") or 6), 10))
            out = [{"tanggal": d["date"], "jenis": d["kind"], "catatan": d["text"]} for d in docs] or \
                  {"hasil": "Tidak ada catatan yang cocok dengan filter ini."}
        elif name == "search_knowledge":
            docs = impl["search_knowledge"](args.get("query") or "", None, min(int(args.get("limit") or 4), 6))
            out = [{"sumber": cite(d), "isi": d["text"]} for d in docs] or \
                  {"hasil": "Tidak ada bagian panduan yang cocok."}
        else:
            return json.dumps({"error": f"tool tidak dikenal: {name}"})
    except Exception as exc:
        return json.dumps({"error": str(exc)})
    return json.dumps(out, ensure_ascii=False)
