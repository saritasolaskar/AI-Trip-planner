"""Descriptions and images from Wikipedia (REST summary API). Text is CC BY-SA, so every
result carries a link back to the article."""
import urllib.parse

from . import cache
from .config import TTL_WIKI, WIKI_URL
from .http import UpstreamError, request_json


def _short(text, limit=320):
    if not text or len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
    return (cut[:end + 1] if end > 120 else cut.rsplit(" ", 1)[0] + "…")


def summary(title):
    """Return a dict for a Wikipedia article, or None when the article does not exist or the
    service is unreachable (the caller then shows 'Information unavailable')."""
    if not title:
        return None
    safe = urllib.parse.quote(title.replace(" ", "_"), safe="")

    def fetch():
        try:
            return request_json(f"{WIKI_URL}/api/rest_v1/page/summary/{safe}")
        except UpstreamError as e:
            if e.status == 404:
                return {"_missing": True}
            raise

    try:
        raw, meta = cache.cached(f"wiki:{title}", TTL_WIKI, fetch)
    except UpstreamError:
        return None
    if raw.get("_missing") or not raw.get("extract"):
        return None
    page = (raw.get("content_urls", {}).get("desktop", {}) or {}).get("page") or f"{WIKI_URL}/wiki/{safe}"
    thumb = raw.get("thumbnail") or {}
    return {
        "title": raw.get("title", title),
        "description": raw.get("description"),
        "text": _short(raw["extract"]),
        "image": thumb.get("source"),
        "page_url": page,
        "coordinates": raw.get("coordinates"),
        "source": "Wikipedia",
        "license": "Text: CC BY-SA 4.0. Image: see the Wikipedia/Wikimedia Commons page.",
        "fetched_at": meta["fetched_at"],
    }
