"""SQLite cache with expiry. If a service is down, the last good answer is served and
flagged as stale, so the website keeps working and is honest about how old the data is."""
import json
import sqlite3
import threading
import time
from datetime import datetime, timezone

from .config import DATA_DIR
from .http import UpstreamError

_lock = threading.Lock()
_conn = None


def _db():
    global _conn
    if _conn is None:
        DATA_DIR.mkdir(exist_ok=True)
        _conn = sqlite3.connect(DATA_DIR / "cache.sqlite", check_same_thread=False)
        _conn.execute("CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, value TEXT NOT NULL, fetched_at REAL NOT NULL)")
        _conn.commit()
    return _conn


def get(key):
    with _lock:
        row = _db().execute("SELECT value, fetched_at FROM cache WHERE key=?", (key,)).fetchone()
    return (json.loads(row[0]), row[1]) if row else None


def put(key, value, fetched_at=None):
    with _lock:
        _db().execute("INSERT OR REPLACE INTO cache (key, value, fetched_at) VALUES (?,?,?)",
                      (key, json.dumps(value), fetched_at if fetched_at is not None else time.time()))
        _db().commit()


def delete(key):
    with _lock:
        _db().execute("DELETE FROM cache WHERE key=?", (key,))
        _db().commit()


def clear():
    with _lock:
        _db().execute("DELETE FROM cache")
        _db().commit()


def iso(ts):
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def cached(key, ttl, fetch, empty_ttl=None):
    """Return (data, meta). meta = {fetched_at, cached, stale, error?}. Raises UpstreamError
    only when the service failed AND nothing was cached."""
    hit = get(key)
    now = time.time()
    if hit and now - hit[1] < ttl:
        return hit[0], {"fetched_at": iso(hit[1]), "cached": True, "stale": False}
    try:
        data = fetch()
    except UpstreamError as e:
        if hit:
            return hit[0], {"fetched_at": iso(hit[1]), "cached": True, "stale": True, "error": str(e)}
        raise
    if empty_ttl is not None and not data:       # an empty list may just mean "service was busy": do not keep it long
        put(key, data, now - (ttl - empty_ttl))
    else:
        put(key, data)
    return data, {"fetched_at": iso(now), "cached": False, "stale": False}
