"""
Fungi-Sense Assistant tahap 1: LLM NVIDIA NIM (OpenAI-compatible) + tools data
live, catatan perkembangan, dan knowledge base dokumen (rancangan: docs/SKEMA_RAG.md).

Konfigurasi dibaca dari Forecast_Jamur/.env setiap kali dipanggil, jadi key
bisa diisi tanpa restart API.
"""

import json
import os
import re

from dotenv import dotenv_values
from openai import APIConnectionError, APIStatusError, AuthenticationError, OpenAI, RateLimitError, PermissionDeniedError

from . import prompts, tools

ENV_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")
MAX_STEPS = 4          # batas putaran tool calling per pertanyaan
MAX_HISTORY = 6        # pesan terakhir (user/assistant) yang ikut dikirim


class AssistantError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def settings():
    """Nilai di .env (dibaca ulang tiap panggilan) diutamakan; nilai kosong di
    .env tidak menimpa variabel environment terminal."""
    file_vals = dotenv_values(ENV_PATH) if os.path.exists(ENV_PATH) else {}

    def get(name, default=""):
        return ((file_vals.get(name) or "").strip() or os.getenv(name, "").strip() or default)

    return {
        "api_key": get("NVIDIA_API_KEY"),
        "base_url": get("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1"),
        "model": get("NVIDIA_CHAT_MODEL"),
        "temperature": float(get("ASSISTANT_TEMPERATURE", "0.2")),
        "max_tokens": int(get("ASSISTANT_MAX_TOKENS", "1200")),
        # Model reasoning (mis. Nemotron) bisa menghabiskan seluruh max_tokens untuk "berpikir"
        # sehingga jawaban kosong; flag ini mematikan mode berpikir lewat chat template.
        "disable_thinking": get("ASSISTANT_DISABLE_THINKING", "true").lower() in ("1", "true", "yes"),
    }


def ready():
    s = settings()
    return bool(s["api_key"].startswith("nvapi-") and s["model"])


def _clean(text):
    # Beberapa model reasoning menyertakan <think>...</think> di content
    return re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()


def _all_kumbung(impl):
    """Ringkasan satu baris per kumbung (status + rekomendasi alat), supaya pertanyaan
    'kumbung mana...' tidak hanya melihat kumbung yang sedang dipilih."""
    status = {r["device_id"]: r for r in impl["get_status"](None)}
    lines = []
    for a in impl["get_actions"](None):
        st = status.get(a["device_id"], {}).get("params", {})
        cond = ", ".join(f"{p} {v['value']} ({v['status']})" for p, v in st.items())
        lines.append(f"- device_id {a['device_id']} {a['name']}: {cond}; Exhaust Fan {a['fan']['state']}, "
                     f"Water Sprayer {a['sprayer']['state']}")
    return "\n".join(lines)


def _live_context(device_id, impl):
    """Data live kumbung yang sedang dipilih + ringkasan semua kumbung, dikirim di awal
    supaya pertanyaan umum tidak butuh banyak request (hemat kuota ~40 request/menit)."""
    overview = "RINGKASAN SEMUA KUMBUNG (rekomendasi alat ON/OFF/TETAP/KONFLIK):\n" + _all_kumbung(impl)
    if device_id is None:
        return overview + "\nTidak ada kumbung yang dipilih. Gunakan tools bila butuh detail."
    return (overview + "\n\nKumbung yang sedang dipilih di dashboard: device_id " + str(device_id) + "\n"
            "STATUS: " + tools.run("get_status", {"device_id": device_id}, impl) + "\n"
            "AKTUATOR: " + tools.run("get_actions", {"device_id": device_id}, impl) + "\n"
            "FORECAST: " + tools.run("get_forecast", {"device_id": device_id}, impl) + "\n"
            "CATATAN PERKEMBANGAN TERBARU: " + tools.run("search_monitoring", {"device_id": device_id, "kind": "harian",
                                                                              "limit": 1}, impl))


def answer(question, device_id, history, impl):
    s = settings()
    if not s["api_key"].startswith("nvapi-"):
        raise AssistantError(503, "NVIDIA_API_KEY belum diisi di Forecast_Jamur/.env")
    if not s["model"]:
        raise AssistantError(503, "NVIDIA_CHAT_MODEL belum diisi di Forecast_Jamur/.env")
    if s["model"].startswith("nvapi-"):
        raise AssistantError(503, "NVIDIA_CHAT_MODEL di .env berisi API key. Isi dengan nama model, "
                                  "mis. nvidia/nemotron-3.5-lightning-30b-a3b (lihat .env.example).")
    client = OpenAI(api_key=s["api_key"], base_url=s["base_url"], timeout=60, max_retries=1)

    messages = [{"role": "system", "content": prompts.system_prompt()}]
    for turn in history[-MAX_HISTORY:]:
        if turn.get("role") in ("user", "assistant") and turn.get("content"):
            messages.append({"role": turn["role"], "content": turn["content"]})
    messages.append({"role": "user", "content":
                     f"DATA LIVE:\n{_live_context(device_id, impl)}\n\nPERTANYAAN: {question}"})

    # force_tool: langkah pertama wajib memanggil minimal satu tool. Tanpa ini model
    # cenderung menjawab hanya dari DATA LIVE kumbung terpilih (tidak mencari riwayat,
    # panduan, atau kumbung lain).
    use_tools, no_think, force_tool, used = True, s["disable_thinking"], True, []
    for _ in range(MAX_STEPS + 3):
        kwargs = dict(model=s["model"], messages=messages, temperature=s["temperature"], max_tokens=s["max_tokens"])
        if use_tools:
            kwargs.update(tools=tools.SCHEMAS, tool_choice="required" if force_tool and not used else "auto")
        if no_think:
            kwargs["extra_body"] = {"chat_template_kwargs": {"enable_thinking": False}}
        try:
            resp = client.chat.completions.create(**kwargs)
        except AuthenticationError:
            raise AssistantError(401, "NVIDIA_API_KEY ditolak. Cek key di build.nvidia.com.")
        except PermissionDeniedError:
            raise AssistantError(403, "NVIDIA menolak otorisasi (403): API key kedaluwarsa/dicabut atau tidak punya akses "
                                      f"ke model {s['model']}. Buat key baru di build.nvidia.com, isi NVIDIA_API_KEY di .env, "
                                      "lalu restart server.")
        except RateLimitError:
            raise AssistantError(429, "Batas request NVIDIA tercapai (±40/menit). Coba lagi sebentar.")
        except APIConnectionError as exc:
            raise AssistantError(502, f"Tidak bisa menghubungi NVIDIA: {exc}")
        except APIStatusError as exc:
            # Model yang menolak flag thinking: ulangi tanpa flag. Model tanpa dukungan
            # tool calling: ulangi tanpa tools (DATA LIVE tetap ada).
            if force_tool and not used and exc.status_code in (400, 422):
                force_tool = False
                continue
            if no_think and exc.status_code in (400, 422):
                no_think = False
                continue
            if use_tools and exc.status_code in (400, 422):
                use_tools = False
                continue
            if exc.status_code == 404:
                raise AssistantError(502, f"Model '{s['model']}' tidak ditemukan atau tidak bisa diakses key ini.")
            raise AssistantError(502, f"Error dari NVIDIA ({exc.status_code}): {exc.message}")

        msg = resp.choices[0].message
        if not msg.tool_calls:
            text = _clean(msg.content)
            if resp.choices[0].finish_reason == "length":
                if not text:
                    raise AssistantError(502, "Jawaban model habis terpakai untuk proses berpikir. Naikkan ASSISTANT_MAX_TOKENS "
                                              "atau pastikan ASSISTANT_DISABLE_THINKING=true di .env.")
                text += "\n\n_(Jawaban terpotong karena batas panjang; tanyakan lebih spesifik atau naikkan ASSISTANT_MAX_TOKENS.)_"
            return {"answer": text or "(model tidak mengembalikan jawaban)",
                    "tools_used": used, "model": s["model"], "tools_enabled": use_tools}

        messages.append({"role": "assistant", "content": msg.content or "",
                         "tool_calls": [tc.model_dump() for tc in msg.tool_calls]})
        for tc in msg.tool_calls:
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            used.append({"name": tc.function.name, "args": args})
            messages.append({"role": "tool", "tool_call_id": tc.id,
                             "content": tools.run(tc.function.name, args, impl)})

    raise AssistantError(502, "Model terlalu banyak memanggil tools tanpa memberi jawaban. Coba ulangi pertanyaan.")
