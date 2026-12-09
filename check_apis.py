#!/usr/bin/env python3
"""Checks every live service from YOUR computer and says exactly what works.

    py check_apis.py              check everything (uses the keys in your .env)
    py check_apis.py --dest goa   check Wikipedia/coordinates for one destination only
    py check_apis.py --skip-ai    do not call Gemini/OpenAI

It makes a handful of small requests (it bypasses the cache on purpose). PASS means the real
service answered in the expected format. WARN means it works but something needs your attention.
SKIP means it was not tested (for example, no API key yet)."""
import argparse
import sys
import time
import urllib.parse

from backend import config as C
from backend import destinations as DEST
from backend import llm, places
from backend.destinations import haversine_km
from backend.http import UpstreamError, request_json

ap = argparse.ArgumentParser()
ap.add_argument("--dest", help="only check this destination id for Wikipedia/coordinates")
ap.add_argument("--skip-ai", action="store_true")
args = ap.parse_args()
results = []


def run(name, fn):
    t0 = time.time()
    try:
        status, detail = fn()
    except UpstreamError as e:
        status, detail = "FAIL", str(e)
    except Exception as e:  # a bug or an unexpected response format
        status, detail = "FAIL", f"{type(e).__name__}: {e}"
    ms = round((time.time() - t0) * 1000)
    print(f"[{status:4}] {name}  ({ms} ms)\n       {detail}")
    results.append((name, status))


goa = DEST.get("goa")


def weather_check():
    r = request_json(f"{C.OPEN_METEO_URL}/v1/forecast", {"latitude": goa["lat"], "longitude": goa["lon"], "timezone": "Asia/Kolkata",
                     "current": "temperature_2m,weather_code", "daily": "temperature_2m_max", "forecast_days": 3})
    cur, daily = r["current"], r["daily"]
    assert "temperature_2m" in cur and daily["time"], "unexpected response format"
    return "PASS", f"Goa now {cur['temperature_2m']} C, reading time {cur['time']} (local), {len(daily['time'])} forecast days"


def geocode_check():
    r = request_json(f"{C.GEOCODING_URL}/v1/search", {"name": "Pune", "count": 1, "countryCode": "IN", "format": "json"})
    x = r["results"][0]
    return "PASS", f"Pune found at {x['latitude']}, {x['longitude']} ({x.get('admin1')})"


def osrm_check():
    pune = DEST.get("pune")
    r = request_json(f"{C.OSRM_URL}/route/v1/driving/{pune['lon']},{pune['lat']};{goa['lon']},{goa['lat']}", {"overview": "false"})
    assert r.get("code") == "Ok", r.get("code")
    km = r["routes"][0]["distance"] / 1000
    return "PASS", f"Pune to Goa by road {km:.0f} km, {r['routes'][0]['duration'] / 3600:.1f} h (public OSRM demo server: light use only)"


def overpass_check():
    q = f"[out:json][timeout:25];nwr[\"tourism\"~\"^(hotel|guest_house)$\"][\"name\"](around:5000,{goa['lat']},{goa['lon']});out center 20;"
    good, bad = [], []
    for url in C.OVERPASS_URLS:
        try:
            r = request_json(url, data="data=" + urllib.parse.quote(q), timeout=40)
            good.append(f"{urllib.parse.urlparse(url).netloc}: {len(r['elements'])} hotels near Goa centre")
        except UpstreamError as e:
            bad.append(f"{urllib.parse.urlparse(url).netloc}: {str(e)[:90]}")
    if not good:
        return "FAIL", "; ".join(bad)
    return ("PASS" if not bad else "WARN"), "; ".join(good + ["(not working: " + b + ")" for b in bad])


def wikipedia_check(d):
    def f():
        def get(title):
            return request_json(f"{C.WIKI_URL}/api/rest_v1/page/summary/{urllib.parse.quote(title.replace(' ', '_'), safe='')}")
        info = get(d["wiki_title"])
        assert info.get("extract"), "article has no text"
        note = "image yes" if info.get("thumbnail") else "no image"
        ref = get(d["coord_check_title"]).get("coordinates")
        if not ref:
            return "WARN", f"text OK, {note}; Wikipedia shows no coordinates for '{d['coord_check_title']}' so ours could not be verified"
        km = haversine_km(d["lat"], d["lon"], ref["lat"], ref["lon"])
        if km > 25:
            return "WARN", f"text OK, {note}; but our coordinates are {km:.0f} km from Wikipedia's. Check data/destinations.json"
        return "PASS", f"text OK, {note}; our coordinates are {km:.1f} km from Wikipedia's for '{d['coord_check_title']}'"
    return f


def ai_check():
    prov = llm.provider()
    if not prov:
        return "SKIP", "No key found. Add GEMINI_API_KEY (free: https://aistudio.google.com/apikey) or OPENAI_API_KEY to .env, then run again."
    cands = llm.discover(prov)
    r = llm.generate("You are a connection test.", [{"role": "user", "content": "Reply with the single word OK."}], max_tokens=256)
    return "PASS", f"{prov} works. Models your key can use (best first): {', '.join(cands[:4]) or 'list unavailable'}. Used '{r['model']}', it answered: {r['text'][:40]!r}"


def models_check():
    import json
    import sklearn
    saved = json.loads((C.MODEL_DIR / "model_meta.json").read_text()).get("sklearn")
    if saved == sklearn.__version__:
        return "PASS", f"saved models match your scikit-learn {sklearn.__version__}"
    return "WARN", f"models were saved with {saved}, you have {sklearn.__version__}. They retrain automatically on the next 'py api.py' (1-2 minutes)."


print("TourismSense AI: live service check\n")
run("Open-Meteo weather", weather_check)
run("Open-Meteo place-name search (geocoding)", geocode_check)
run("OSRM routing", osrm_check)
run("OpenStreetMap / Overpass", overpass_check)
for d in DEST.all_destinations():
    if not args.dest or d["id"] == args.dest:
        run(f"Wikipedia + coordinates: {d['name']}", wikipedia_check(d))
if args.skip_ai:
    print("[SKIP] AI assistant (--skip-ai)")
else:
    run("AI assistant (Gemini / OpenAI)", ai_check)
run("Saved machine-learning models", models_check)
bad = [n for n, s in results if s == "FAIL"]
warn = [n for n, s in results if s == "WARN"]
print(f"\n{len(results)} checks: {sum(s == 'PASS' for _, s in results)} passed, {len(warn)} warnings, {len(bad)} failed, {sum(s == 'SKIP' for _, s in results)} skipped")
if bad:
    print("Failed:", "; ".join(bad), "\nA failure here means that feature will show 'unavailable' on the website. Check your internet connection and firewall, then run again.")
sys.exit(1 if bad else 0)
