"""BM25 sederhana, dipakai bersama oleh catatan perkembangan dan knowledge base."""

import math
import re
from collections import Counter

SYNONYMS = {"co2": "co2 karbondioksida", "carbondioxide": "co2 karbondioksida", "karbondioksida": "co2 karbondioksida",
            "kelembaban": "kelembapan", "humidity": "kelembapan", "lembab": "lembap",
            "temperature": "suhu", "temperatur": "suhu",
            "kipas": "kipas fan", "fan": "fan kipas", "penyemprot": "penyemprot sprayer", "sprayer": "sprayer penyemprot"}


PARTICLES = ("nya", "lah", "kah", "pun")


def _stem(w):
    """Buang partikel/akhiran ringan Bahasa Indonesia (tudungnya -> tudung)."""
    for suf in PARTICLES:
        if w.endswith(suf) and len(w) - len(suf) >= 4:
            return w[:-len(suf)]
    return w


def tokens(text):
    words = re.findall(r"[a-z0-9₂]+", text.lower())
    return [_stem(t) for w in words for t in SYNONYMS.get(w, w).split()]


def scores(query, texts, k1=1.2, b=0.75):
    toks = [tokens(t) for t in texts]
    if not toks:
        return []
    n, avg = len(toks), (sum(len(t) for t in toks) / len(toks)) or 1
    df = Counter(w for t in toks for w in set(t))
    qs = set(tokens(query))
    out = []
    for t in toks:
        tf = Counter(t)
        out.append(sum(math.log(1 + (n - df[w] + .5) / (df[w] + .5)) * tf[w] * (k1 + 1)
                       / (tf[w] + k1 * (1 - b + b * len(t) / avg)) for w in qs if w in tf))
    return out
