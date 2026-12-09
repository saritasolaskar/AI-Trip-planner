"""Curated destination list (data/destinations.json) and small geo helpers."""
import json
import math
import re

from .config import DATA_DIR

_cache = None


def _load():
    global _cache
    if _cache is None:
        _cache = json.loads((DATA_DIR / "destinations.json").read_text(encoding="utf-8"))["destinations"]
    return _cache


def all_destinations():
    return _load()


def get(dest_id):
    return next((d for d in _load() if d["id"] == dest_id), None)


_DEV = "\u0900-\u097F"


def find_in_text(text):
    """Ids of destinations mentioned in free text, by name or alias in English, Hindi or Marathi.
    (\\b does not work with Devanagari vowel signs, so boundaries are written by hand; Devanagari
    aliases also match when a suffix follows, e.g. Marathi 'मुंबईत' = 'in Mumbai'.)"""
    t = (text or "").lower()
    out = []
    for d in _load():
        for alias in d["aliases"]:
            a = alias.lower()
            if re.search("[" + _DEV + "]", a):
                pat = r"(?<![\w" + _DEV + "])" + re.escape(a) + "[" + _DEV + "]*"
            else:
                pat = r"(?<![\w" + _DEV + "])" + re.escape(a) + r"(?![\w" + _DEV + "])"
            if re.search(pat, t):
                out.append(d["id"])
                break
    return out


def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))
