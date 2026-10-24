"""
Fungi-Sense Forecast API
========================
Pola "hitung sekali, baca berkali-kali":
  - Device / replay  -> POST /ingest            (simpan data sensor)
  - Scheduler        -> tiap FORECAST_INTERVAL_SEC, forecast device yang ada data baru
  - Dashboard        -> GET /status, /forecast, /history (hanya baca DB)

Jalankan (dari folder Forecast_Jamur):
    pip install fastapi uvicorn pandas numpy joblib xgboost scikit-learn catboost lightgbm
    GBM_DIR=. CATBOOST_DIR=model_tersimpan uvicorn forecast_api.main:app --reload
Dashboard: http://localhost:8000/  ·  Dokumentasi API: http://localhost:8000/docs
"""

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime
from typing import List, Optional, Union

import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from pydantic import BaseModel

from . import db
from .config import DEVICE_MAP, FORECAST_INTERVAL_SEC, HORIZONS, PARAMS
from .engine import evaluate, load_thresholds, recommend_actuators, run_device
from .registry import ModelRegistry
from rag import assistant, calibration, knowledge, monitoring

log = logging.getLogger("fungisense")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

registry = ModelRegistry()
thresholds = load_thresholds()
dirty_devices = set()  # device yang menerima data baru sejak forecast terakhir
last_run = {"at": None, "devices": 0, "forecasts": 0, "seconds": None}
MONITOR_EVERY_SEC = 30  # catatan perkembangan diperbarui paling sering tiap 30 detik
monitor_state = {"at": None, "pending": set(), "last": 0.0}
CALIBRATION_EVERY_SEC = 300  # statistik kalibrasi (panduan × data) diperbarui tiap 5 menit
calibration_state = {"result": None, "last": 0.0}


class ChatTurn(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    question: str
    device_id: Optional[int] = None
    history: List[ChatTurn] = []


class Reading(BaseModel):
    device_id: int
    recorded_at: datetime
    temperature: float
    humidity: float
    carbondioxide: float


def forecast_dirty():
    devices = sorted(dirty_devices)
    dirty_devices.difference_update(devices)
    start, total = datetime.now(), 0
    for device_id in devices:
        try:
            total += len(run_device(device_id, registry, thresholds))
        except Exception:
            log.exception("Forecast gagal untuk device %s", device_id)
    last_run.update(at=start.isoformat(timespec="seconds"), devices=len(devices), forecasts=total,
                    seconds=round((datetime.now() - start).total_seconds(), 3))
    if devices:
        log.info("Forecast %d device, %d prediksi, %.2fs", len(devices), total, last_run["seconds"])
    update_monitoring(devices)


def update_monitoring(devices, force=False):
    """Perbarui catatan perkembangan (sumber retrieval asisten) secara inkremental."""
    monitor_state["pending"].update(devices)
    now = datetime.now().timestamp()
    if not monitor_state["pending"] or (not force and now - monitor_state["last"] < MONITOR_EVERY_SEC):
        return
    pending = sorted(monitor_state["pending"])
    monitor_state["pending"].difference_update(pending)
    monitor_state["last"] = now
    try:
        monitoring.build(pending, thresholds)
        monitor_state["at"] = datetime.now().isoformat(timespec="seconds")
    except Exception:
        log.exception("Gagal memperbarui catatan perkembangan")
    if force or now - calibration_state["last"] >= CALIBRATION_EVERY_SEC:
        refresh_calibration()


def refresh_calibration():
    """Hitung ulang kalibrasi panduan × dashboard dan ingest ulang dokumennya."""
    calibration_state["last"] = datetime.now().timestamp()
    try:
        calibration_state["result"] = calibration.build()
        knowledge.ingest(calibration.OUTPUT)
    except Exception:
        log.exception("Gagal memperbarui kalibrasi")


async def scheduler():
    while True:
        await asyncio.sleep(FORECAST_INTERVAL_SEC)
        if dirty_devices:
            await asyncio.to_thread(forecast_dirty)


@asynccontextmanager
async def lifespan(app):
    db.init()
    monitoring.init()
    knowledge.init()
    registry.load()
    await asyncio.to_thread(knowledge.ingest_all)
    await asyncio.to_thread(update_monitoring, list(DEVICE_MAP), True)
    log.info("Knowledge base: %s", ", ".join(f"{k['source']} ({k['chunks']} chunk)" for k in knowledge.sources()))
    log.info("Model termuat: %d, hilang: %d", len(registry.entries), len(registry.missing))
    task = asyncio.create_task(scheduler())
    yield
    task.cancel()


app = FastAPI(title="Fungi-Sense Forecast API", version="0.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


DASHBOARD = os.path.join(os.path.dirname(__file__), "static", "dashboard.html")


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse("/dashboard")


@app.get("/dashboard", include_in_schema=False)
def dashboard():
    return FileResponse(DASHBOARD)


# --- Ingest -----------------------------------------------------------------------

@app.post("/ingest")
def ingest(payload: Union[Reading, List[Reading]]):
    """Terima satu reading atau batch. Format sama untuk ESP32 maupun replay."""
    readings = payload if isinstance(payload, list) else [payload]
    unknown = {r.device_id for r in readings} - DEVICE_MAP.keys()
    if unknown:
        raise HTTPException(422, f"device_id tidak dikenal: {sorted(unknown)}")
    db.insert_readings([{**r.model_dump(), "recorded_at": r.recorded_at.isoformat(sep=" ")} for r in readings])
    dirty_devices.update(r.device_id for r in readings)
    return {"accepted": len(readings)}


# --- Baca (dashboard / aktuator) ---------------------------------------------------

@app.get("/status")
def status(device_id: Optional[int] = None):
    """Kondisi aktual terakhir per device + status Normal/Peringatan/Kritis."""
    out = []
    for r in db.latest_readings():
        if device_id is not None and r["device_id"] != device_id:
            continue
        params = {}
        for p in PARAMS:
            st, action = evaluate(p, r[p], r["device_id"], thresholds)
            params[p] = {"value": r[p], "status": st, "action": action}
        out.append({"device_id": r["device_id"], "name": DEVICE_MAP[r["device_id"]],
                    "recorded_at": r["recorded_at"], "params": params})
    return sorted(out, key=lambda x: x["device_id"])


@app.get("/forecast")
def forecast(device_id: Optional[int] = None,
             param: Optional[str] = Query(None, enum=PARAMS),
             horizon: Optional[str] = Query(None, enum=list(HORIZONS))):
    """Forecast terbaru yang sudah dihitung scheduler (tidak memicu inference)."""
    return db.get_forecasts(device_id, param, horizon)


@app.get("/alerts")
def alerts(min_status: str = Query("Peringatan", enum=["Peringatan", "Kritis"])):
    """Forecast yang masuk area peringatan/kritis: early warning."""
    levels = {"Peringatan": ["Peringatan", "Kritis"], "Kritis": ["Kritis"]}[min_status]
    return [f for f in db.get_forecasts() if f["status"] in levels]


@app.get("/actions")
def actions(device_id: Optional[int] = None):
    """Rekomendasi Exhaust Fan & Water Sprayer per kumbung, dari kondisi aktual
    + forecast <= 30 menit. Hanya rekomendasi, tidak mengontrol alat."""
    forecasts = db.get_forecasts(device_id)
    out = []
    for r in db.latest_readings():
        if device_id is not None and r["device_id"] != device_id:
            continue
        fc = [f for f in forecasts if f["device_id"] == r["device_id"]]
        out.append({"device_id": r["device_id"], "name": DEVICE_MAP[r["device_id"]],
                    "recorded_at": r["recorded_at"], **recommend_actuators(r, fc, thresholds)})
    return sorted(out, key=lambda x: x["device_id"])


# --- Fungi-Sense Assistant (RAG tahap 1) ----------------------------------------

ASSISTANT_TOOLS = {
    "get_status": lambda device_id=None: status(device_id),
    "get_forecast": lambda device_id, param=None, horizon=None: forecast(device_id, param, horizon),
    "get_actions": lambda device_id=None: actions(device_id),
    "search_monitoring": monitoring.search,
    "search_knowledge": knowledge.search,
}


@app.post("/chat")
def chat(req: ChatRequest):
    """Tanya-jawab kondisi greenhouse. LLM NVIDIA NIM + tools /status, /forecast, /actions."""
    if not req.question.strip():
        raise HTTPException(422, "Pertanyaan kosong")
    if req.device_id is not None and req.device_id not in DEVICE_MAP:
        raise HTTPException(422, f"device_id tidak dikenal: {req.device_id}")
    try:
        return assistant.answer(req.question.strip(), req.device_id,
                                [t.model_dump() for t in req.history], ASSISTANT_TOOLS)
    except assistant.AssistantError as exc:
        raise HTTPException(exc.status, str(exc))


@app.get("/monitoring")
def monitoring_notes(device_id: Optional[int] = None, kind: Optional[str] = Query(None, enum=["harian", "kejadian"]),
                     q: Optional[str] = None, date_from: Optional[str] = None, date_to: Optional[str] = None,
                     limit: int = Query(10, gt=0, le=100)):
    """Catatan perkembangan otomatis (ringkasan harian & kejadian) yang juga dibaca asisten."""
    return monitoring.search(q, device_id, date_from, date_to, kind, limit)


@app.post("/monitoring/rebuild")
def monitoring_rebuild():
    """Bangun ulang seluruh catatan perkembangan dari awal."""
    return monitoring.build(list(DEVICE_MAP), thresholds, full=True)


@app.get("/knowledge")
def knowledge_search(q: str, limit: int = Query(4, gt=0, le=20)):
    """Cari potongan panduan budidaya / dokumen kalibrasi (sama dengan yang dipakai asisten)."""
    return [{**d, "cite": knowledge.cite(d)} for d in knowledge.search(q, None, limit)]


@app.get("/knowledge/sources")
def knowledge_sources():
    return knowledge.sources()


@app.post("/knowledge/rebuild")
def knowledge_rebuild():
    """Ingest ulang semua file di folder knowledge/ (panggil setelah menambah/mengganti dokumen)."""
    refresh_calibration()
    return knowledge.ingest_all()


@app.get("/calibration")
def calibration_result():
    """Kalibrasi panduan budidaya jamur tiram × threshold & data dashboard."""
    if calibration_state["result"] is None:
        refresh_calibration()
    return calibration_state["result"]


@app.get("/history")
def history(device_id: int, hours: float = Query(24, gt=0, le=24 * 31)):
    """Data aktual untuk line chart (digabung dengan /forecast di frontend)."""
    latest = {r["device_id"]: r["recorded_at"] for r in db.latest_readings()}
    if device_id not in latest:
        return []
    since = (pd.Timestamp(latest[device_id]) - pd.Timedelta(hours=hours)).isoformat(sep=" ")
    return db.readings_between(device_id, since)


@app.get("/dataset")
def dataset(period_days: int = Query(7, gt=0)):
    """Progres pengumpulan data per device untuk halaman Dataset di dashboard."""
    devices = db.dataset_progress(period_days)
    for d in devices:
        d["name"] = DEVICE_MAP[d["device_id"]]
    return {"total_rows": sum(d["rows"] for d in devices), "columns": 5,
            "period_days": period_days, "devices": devices}


# --- Operasional / admin -------------------------------------------------------

@app.get("/health")
def health():
    return {"models_loaded": len(registry.entries), "models_missing": len(registry.missing),
            "pending_devices": sorted(dirty_devices), "last_run": last_run,
            "interval_sec": FORECAST_INTERVAL_SEC, "assistant_ready": assistant.ready(),
            "monitoring_updated": monitor_state["at"]}


@app.get("/models")
def models():
    return registry.summary()


@app.post("/models/reload")
def reload_models():
    """Panggil setelah upload model baru ke folder artefak."""
    registry.load()
    return {"models_loaded": len(registry.entries), "missing": registry.missing, "errors": registry.errors}


@app.post("/forecast/run")
def run_now(device_id: Optional[int] = None):
    """Paksa forecast sekarang (tanpa menunggu scheduler)."""
    dirty_devices.update([device_id] if device_id is not None else DEVICE_MAP.keys())
    forecast_dirty()
    return last_run
