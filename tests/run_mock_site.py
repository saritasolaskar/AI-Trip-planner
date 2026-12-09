"""Starts the real website against mock outside services (for the browser tests).
   python tests/run_mock_site.py [--nokey]   -> http://127.0.0.1:5000  (mock services on :5059)"""
import os, sys, sqlite3, tempfile
from pathlib import Path
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
MOCK, PORT = int(os.environ.get("MOCK_PORT", "5059")), int(os.environ.get("SITE_PORT", "5000"))
base = f"http://127.0.0.1:{MOCK}"
os.environ.update({"OPEN_METEO_URL": base, "GEOCODING_URL": base, "OVERPASS_URLS": base + "/api/interpreter", "OSRM_URL": base, "WIKI_URL": base,
                   "GEMINI_BASE_URL": base, "OPENAI_BASE_URL": base, "LIVE_CROWD_TOKEN": "sensor-secret", "SECRET_KEY": "ui-test", "OVERPASS_RETRY_DELAY": "0"})
for k in ("GEMINI_API_KEY", "OPENAI_API_KEY", "GOOGLE_API_KEY", "GEMINI_MODEL", "OPENAI_MODEL"): os.environ.pop(k, None)
if "--nokey" not in sys.argv: os.environ["GEMINI_API_KEY"] = "test-gemini-key"
from tests import mock_services as ms
if "--nomock" not in sys.argv: ms.start(MOCK)
from backend import cache, db
cache._conn = sqlite3.connect(":memory:", check_same_thread=False)
cache._conn.execute("CREATE TABLE cache (key TEXT PRIMARY KEY, value TEXT NOT NULL, fetched_at REAL NOT NULL)")
db.DB_PATH = Path(tempfile.mkdtemp()) / "ui.db"
import api
api.app.run(host="127.0.0.1", port=PORT, debug=False, threaded=True)
