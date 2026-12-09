"""Unit tests for the live-data services, run against the local mock servers (no internet)."""
import os, sys, tempfile, shutil
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.update({"OPEN_METEO_URL": "http://127.0.0.1:5055", "GEOCODING_URL": "http://127.0.0.1:5055",
                   "OVERPASS_URLS": "http://127.0.0.1:5055/api/interpreter", "OSRM_URL": "http://127.0.0.1:5055",
                   "WIKI_URL": "http://127.0.0.1:5055", "OVERPASS_RETRY_DELAY": "0"})
from tests import mock_services
mock_services.start(5055)
from backend import cache, destinations as dst, weather, places, wiki, routing
from backend.http import UpstreamError
import backend.config as cfg
cfg.DATA_DIR  # cache DB lives in data/; use a throwaway copy of the cache for tests
cache._conn = None
import sqlite3; cache._conn = sqlite3.connect(":memory:", check_same_thread=False)
cache._conn.execute("CREATE TABLE cache (key TEXT PRIMARY KEY, value TEXT NOT NULL, fetched_at REAL NOT NULL)")
ok = 0
def check(name, cond, extra=""):
    global ok
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if extra and not cond else ""))
    ok += bool(cond); return cond
goa = dst.get("goa")
check("destinations load (8)", len(dst.all_destinations()) == 8)
check("find_in_text by alias", dst.find_in_text("Is Baga busy and what about Jaipur?") == ["goa", "jaipur"])
w = weather.get_weather(goa)
check("weather: current + 7 days", w["current"]["temperature_c"] == 31.2 and len(w["daily"]) == 7 and w["current"]["summary"] == "Partly cloudy")
check("weather: update time shown", w["observed_at"] == "2026-11-03T10:15" and w["fetched_at"].endswith("Z"))
types = {a["type"] for a in w["advisories"]}
check("weather: derived advisories (rain/heat/wind/storm/cold)", {"heavy_rain", "heat", "wind", "thunderstorm", "cold"} <= types, types)
req = [r for r in mock_services.STATE["requests"] if r["path"] == "/v1/forecast"][0]
check("weather: request has coords+timezone", req["query"]["latitude"] == "15.4909" and req["query"]["timezone"] == "Asia/Kolkata")
n = len(mock_services.STATE["requests"]); weather.get_weather(goa)
check("weather: second call served from cache", len(mock_services.STATE["requests"]) == n)
mock_services.STATE["mode"] = {"weather_down"}
cache.put("weather:goa:7", cache.get("weather:goa:7")[0]); cache._conn.execute("UPDATE cache SET fetched_at=1 WHERE key='weather:goa:7'")
w2 = weather.get_weather(goa)
check("weather: outage -> stale cache, flagged", w2["stale"] is True and w2["current"]["temperature_c"] == 31.2)
try:
    weather.get_weather(dst.get("pune")); check("weather: outage + empty cache raises", False)
except UpstreamError: check("weather: outage + empty cache raises", True)
mock_services.STATE["mode"] = set()
items, meta = places.get_places(goa, "attractions")
names = [i["name"] for i in items]
check("places: unnamed dropped, duplicate merged", None not in names and names.count("Fort Aguada") == 1 and len(items) == 5, names)
check("places: notable (Wikipedia-linked) first", names[0] in ("Fort Aguada", "Basilica of Bom Jesus"), names)
fa = next(i for i in items if i["name"] == "Fort Aguada")
check("places: accessibility/fees/hours kept as tagged", fa["accessibility"]["wheelchair"] == "limited" and fa["opening_hours"] == "Mo-Su 09:30-18:00" and fa["charge"] == "25 INR")
check("places: OSM link + source label", fa["osm_url"].endswith("/way/71") and "OpenStreetMap" in meta["source"])
hotels, _ = places.get_places(goa, "hotels")
hsv = next(h for h in hotels if h["name"] == "Hotel Sea View")
check("hotels: contact + amenities + stars, no price field", hsv["website"] and hsv["phone"] and "Wi-Fi" in hsv["amenities"] and hsv["stars"] == "3" and "price" not in hsv)
check("hotels: unnamed dropped", len(hotels) == 2)
hosp, _ = places.get_places(goa, "hospitals")
check("hospitals: unnamed ones kept (name None)", len(hosp) == 2 and any(h["name"] is None for h in hosp))
for cat, expect in (("restaurants", 2), ("police", 1), ("pharmacies", 1), ("transport", 1)):
    check(f"places: {cat}", len(places.get_places(goa, cat)[0]) == expect)
places.add_wikipedia(items)
check("wikipedia enrichment (linked attractions only)", fa.get("wiki") and fa["wiki"]["page_url"].startswith("http") and next(i for i in items if i["name"] == "Baga Beach").get("wiki") is None)
check("wikipedia text shortened at a sentence", fa["wiki"]["text"].endswith("."))
check("wiki: missing article -> None", wiki.summary("Nonexistent_Place") is None)
try: places.get_places(goa, "bogus"); check("places: bad category rejected", False)
except ValueError: check("places: bad category rejected", True)
mock_services.STATE["mode"] = {"overpass_down"}
try: places.get_places(dst.get("jaipur"), "hotels"); check("places: outage + empty cache raises", False)
except UpstreamError: check("places: outage + empty cache raises", True)
mock_services.STATE["mode"] = set()
g = routing.geocode("Pune"); check("geocode", g and g[0]["lat"] == 18.5196 and g[0]["region"] == "Maharashtra")
check("geocode: unknown -> empty", routing.geocode("Zzzzville") == [])
r = routing.route(18.52, 73.85, 15.49, 73.83)
check("route: OSRM distance/duration/geometry", r["distance_km"] == 449.3 and r["duration_min"] == 450 and r["geometry"] and not r["approximate"])
mock_services.STATE["mode"] = {"osrm_down"}
r2 = routing.route(18.0, 73.0, 15.0, 73.0)
check("route: outage -> labelled straight-line", r2["approximate"] and r2["distance_km"] > 300 and "Straight-line" in r2["source"])
# ---- busy public server, failover, short-lived empties, refresh
import time as _t
pune = dst.get("pune")
mock_services.STATE["mode"] = {"overpass_remark"}
try: places.get_places(pune, "hotels"); check("places: busy server (HTTP 200 + 'timed out' remark) is an ERROR, not 'no hotels'", False)
except UpstreamError as e: check("places: busy server (HTTP 200 + 'timed out' remark) is an ERROR, not 'no hotels'", "too busy" in str(e))
mock_services.STATE["mode"] = set()
check("places: that busy answer was NOT cached (works right after recovery)", len(places.get_places(pune, "hotels")[0]) == 2)
places.OVERPASS_URLS[:] = ["http://127.0.0.1:9/api/interpreter", "http://127.0.0.1:5055/api/interpreter"]
check("places: first server unreachable -> fails over to the second", len(places.get_places(dst.get("manali"), "hotels")[0]) == 2)
places.OVERPASS_URLS[:] = ["http://127.0.0.1:5055/api/interpreter"]
mock_services.STATE["mode"] = {"overpass_empty"}
check("places: a genuinely empty answer is returned as empty", places.get_places(dst.get("lonavala"), "hotels")[0] == [])
row = cache._conn.execute("SELECT fetched_at FROM cache WHERE key LIKE 'places:lonavala:hotels%'").fetchone()
age_left = _t.time() - row[0]
check("places: empty answer is trusted only ~10 minutes (not 7 days)", age_left > 6 * 24 * 3600)
cache._conn.execute("UPDATE cache SET fetched_at = fetched_at - 700 WHERE key LIKE 'places:lonavala:hotels%'")
mock_services.STATE["mode"] = set()
check("places: an old empty answer is re-checked and now finds hotels", len(places.get_places(dst.get("lonavala"), "hotels")[0]) == 2)
n = len([r for r in mock_services.STATE["requests"] if r["path"] == "/api/interpreter"]); places.get_places(dst.get("lonavala"), "hotels")
check("places: normal call served from cache", len([r for r in mock_services.STATE["requests"] if r["path"] == "/api/interpreter"]) == n)
places.get_places(dst.get("lonavala"), "hotels", refresh=True)
check("places: refresh=True forces a new lookup (Try again button)", len([r for r in mock_services.STATE["requests"] if r["path"] == "/api/interpreter"]) == n + 1)
print(f"\n{ok} checks passed")
sys.exit(0)
