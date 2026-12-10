"""
Knowledge base dokumen (PDF/Markdown di folder knowledge/) untuk Fungi-Sense
Assistant: ekstraksi teks, pembersihan, chunking per bagian, simpan ke tabel
knowledge_chunks (fungisense.db), dan pencarian BM25.

PDF hasil kompresi sering punya lapisan teks ganda (setiap baris/kata muncul
dua kali); clean_line() menghapus pengulangan bersebelahan tersebut.
"""

import os
import re
from datetime import datetime

from forecast_api import db

from . import bm25

KNOWLEDGE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "knowledge")
CHUNK_WORDS = 220   # target panjang chunk (kata)
CALIBRATION_FILE = "kalibrasi_pdf_dashboard.md"

SCHEMA = """
CREATE TABLE IF NOT EXISTS knowledge_chunks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,        -- nama file
    title TEXT NOT NULL,         -- judul dokumen untuk sitasi
    page INTEGER,                -- halaman (PDF) atau NULL
    section TEXT,                -- judul bagian terdekat
    text TEXT NOT NULL,
    ingested_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_knowledge_source ON knowledge_chunks (source);
"""

# Judul tampilan per file (untuk sitasi); file lain memakai nama file
TITLES = {
    "budidaya-jamur-tiram.pdf": "Budidaya Jamur Tiram (PDF)",
    "kalibrasi_pdf_dashboard.md": "Kalibrasi Panduan Budidaya × Dashboard",
    "sensor_feedback_mqtt.md": "Sensor Feedback Aktuator & MQTT",
}

PHRASE = re.compile(r"(.{10,}) ?\1")
WORD = re.compile(r"(\w{4,}[.,]?) ?\1(?=\W|$)")
FIXES = [(re.compile(r"(\d{2})\1o+C"), r"\1°C"), (re.compile(r"CO22"), "CO2"),
         (re.compile(r"(\d+)[′’]C"), r"\1°C"), (re.compile(r"(°C\.)\d+°C\."), r"\1"), (re.compile(r"•+"), "•")]


def init():
    with db.connect() as c:
        c.executescript(SCHEMA)


def clean_line(s):
    s = re.sub(r"\s+", " ", s.replace("\xa0", " ")).strip()
    prev = None
    while prev != s:
        prev = s
        s = WORD.sub(r"\1", PHRASE.sub(r"\1", s))
    for rx, rep in FIXES:
        s = rx.sub(rep, s)
    return s


def _pages(path):
    """List (nomor_halaman, teks) dari PDF atau Markdown/teks."""
    if path.lower().endswith(".pdf"):
        from pypdf import PdfReader
        out = []
        for i, page in enumerate(PdfReader(path).pages, 1):
            lines = [clean_line(l) for l in page.extract_text(extraction_mode="layout").splitlines()]
            out.append((i, re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()))
        return out
    with open(path, encoding="utf-8") as f:
        return [(None, f.read())]


def _is_heading(line):
    words = line.split()
    return (0 < len(words) <= 9 and not line.endswith((".", ",", ":", ";")) and line[0].isupper()
            and not line.startswith(("•", "-", "|"))) or line.startswith("#")


def _chunks(pages):
    """Gabungkan paragraf menjadi chunk ±CHUNK_WORDS kata, tanpa memotong paragraf,
    dan catat halaman + judul bagian terdekat."""
    out, buf, buf_page, section = [], [], None, None

    def flush():
        if buf:
            out.append({"page": buf_page, "section": section, "text": "\n".join(buf).strip()})
            buf.clear()

    def add(para, page):
        nonlocal buf_page
        para = para.strip()
        if not para:
            return
        if buf and sum(len(p.split()) for p in buf) + len(para.split()) > CHUNK_WORDS:
            flush()
        if not buf:
            buf_page = page
        buf.append(para)

    for page, text in pages:
        for para in re.split(r"\n\s*\n", text):
            # Judul bisa menempel di tengah paragraf: periksa setiap baris
            piece = []
            for line in para.splitlines():
                if _is_heading(line.strip()):
                    add("\n".join(piece), page)
                    piece = []
                    flush()
                    section = line.strip().lstrip("# ").strip()
                piece.append(line)
            add("\n".join(piece), page)
    flush()
    return out


def ingest(path):
    name = os.path.basename(path)
    title = TITLES.get(name, os.path.splitext(name)[0])
    chunks = _chunks(_pages(path))
    now = datetime.now().isoformat(timespec="seconds")
    with db.connect() as c:
        c.execute("DELETE FROM knowledge_chunks WHERE source = ?", (name,))
        c.executemany("INSERT INTO knowledge_chunks (source, title, page, section, text, ingested_at) "
                      "VALUES (?, ?, ?, ?, ?, ?)",
                      [(name, title, ch["page"], ch["section"], ch["text"], now) for ch in chunks])
    return len(chunks)


def ingest_all(folder=KNOWLEDGE_DIR):
    files = sorted(f for f in os.listdir(folder) if f.lower().endswith((".pdf", ".md", ".txt")))
    with db.connect() as c:  # hapus chunk dari file yang sudah tidak ada di folder
        for (src,) in c.execute("SELECT DISTINCT source FROM knowledge_chunks").fetchall():
            if src not in files:
                c.execute("DELETE FROM knowledge_chunks WHERE source = ?", (src,))
    return {f: ingest(os.path.join(folder, f)) for f in files}


def sources():
    with db.connect() as c:
        return [dict(r) for r in c.execute(
            "SELECT source, title, COUNT(*) AS chunks, MAX(page) AS pages, MAX(ingested_at) AS ingested_at "
            "FROM knowledge_chunks GROUP BY source ORDER BY source").fetchall()]


def search(query, source=None, limit=4):
    q, args = "SELECT * FROM knowledge_chunks", []
    if source:
        q += " WHERE source = ?"
        args.append(source)
    with db.connect() as c:
        docs = [dict(r) for r in c.execute(q, args).fetchall()]
    ranked = sorted(((s, d) for s, d in zip(bm25.scores(query, [f"{d['section'] or ''}\n{d['text']}" for d in docs]),
                                             docs) if s > 0), key=lambda x: -x[0])
    # Dokumen kalibrasi banyak memuat istilah umum (suhu, kelembapan); batasi 1
    # potongan supaya isi panduan aslinya tetap terambil
    out, per_source = [], {}
    for _, d in ranked:
        cap = 1 if d["source"] == CALIBRATION_FILE else limit
        if per_source.get(d["source"], 0) < cap:
            out.append(d)
            per_source[d["source"]] = per_source.get(d["source"], 0) + 1
        if len(out) == limit:
            break
    return out


def cite(d):
    return d["title"] + (f" hal. {d['page']}" if d["page"] else "") + (f" – {d['section']}" if d["section"] else "")
