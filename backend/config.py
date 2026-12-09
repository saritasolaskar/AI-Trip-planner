"""Settings. Everything secret comes from the environment or a local `.env` file.
Real environment variables win over `.env`. Nothing here is ever sent to the browser."""
import os
import re
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
MODEL_DIR = BASE_DIR / "models"


def _load_env_file(path):
    """Tiny .env reader: KEY=value, optional quotes, '# comments', optional 'export ' prefix,
    and tolerates the invisible byte-order mark that Windows Notepad can add."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[7:]
        key, value = line.split("=", 1)
        value = value.strip()
        if value[:1] in ("'", '"') and value.count(value[0]) >= 2:
            value = value[1:value.index(value[0], 1)]
        else:
            value = re.split(r"\s+#", value, maxsplit=1)[0].strip()
        os.environ.setdefault(key.strip(), value)


_load_env_file(BASE_DIR / ".env")


def env(name, default=""):
    return os.environ.get(name, default).strip()


# ---- language-model provider (Gemini or OpenAI) ----
LLM_PROVIDER = env("LLM_PROVIDER", "auto").lower()          # auto | gemini | openai
GEMINI_API_KEY = env("GEMINI_API_KEY") or env("GOOGLE_API_KEY")
GEMINI_MODEL = env("GEMINI_MODEL")                           # empty = discover from the provider
GEMINI_BASE_URL = env("GEMINI_BASE_URL", "https://generativelanguage.googleapis.com").rstrip("/")
OPENAI_API_KEY = env("OPENAI_API_KEY")
OPENAI_MODEL = env("OPENAI_MODEL")                           # empty = discover from the provider
OPENAI_BASE_URL = env("OPENAI_BASE_URL", "https://api.openai.com").rstrip("/")

# ---- free, key-less data services (base URLs can be changed, e.g. for tests or self-hosting) ----
OPEN_METEO_URL = env("OPEN_METEO_URL", "https://api.open-meteo.com").rstrip("/")
GEOCODING_URL = env("GEOCODING_URL", "https://geocoding-api.open-meteo.com").rstrip("/")
OVERPASS_URLS = [u.strip() for u in env(
    "OVERPASS_URLS", "https://overpass-api.de/api/interpreter,https://overpass.kumi.systems/api/interpreter"
).split(",") if u.strip()]
OSRM_URL = env("OSRM_URL", "https://router.project-osrm.org").rstrip("/")
WIKI_URL = env("WIKI_URL", "https://en.wikipedia.org").rstrip("/")

APP_CONTACT = env("APP_CONTACT", "student-project")
USER_AGENT = f"TourismSenseAI/2.0 (college project; {APP_CONTACT})"

# ---- optional live-crowd ingestion (sensors / a crowd-data provider POST readings here) ----
LIVE_CROWD_TOKEN = env("LIVE_CROWD_TOKEN")
LIVE_CROWD_MAX_AGE_MIN = int(env("LIVE_CROWD_MAX_AGE_MIN", "30") or 30)

# ---- cache lifetimes (seconds) ----
OVERPASS_RETRY_DELAY = float(env("OVERPASS_RETRY_DELAY", "4") or 4)   # seconds to wait before one retry round
TTL_EMPTY = 10 * 60                                                       # an EMPTY answer is only trusted for 10 minutes
TTL_WEATHER = 30 * 60
TTL_PLACES = 7 * 24 * 3600
TTL_WIKI = 30 * 24 * 3600
TTL_ROUTE = 7 * 24 * 3600
TTL_GEOCODE = 30 * 24 * 3600


def secret_key():
    """Flask session key: from SECRET_KEY, else generated once and kept in data/.secret_key."""
    key = env("SECRET_KEY")
    if key:
        return key
    path = DATA_DIR / ".secret_key"
    if path.exists():
        return path.read_text().strip()
    key = secrets.token_hex(32)
    path.write_text(key)
    return key
