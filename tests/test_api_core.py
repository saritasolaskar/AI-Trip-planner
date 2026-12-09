"""API tests (Flask test client) against the mock outside services. No internet needed."""
import json, os, sqlite3, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
os.environ.update({"OPEN_METEO_URL": "http://127.0.0.1:5057", "GEOCODING_URL": "http://127.0.0.1:5057",
                   "OVERPASS_URLS": "http://127.0.0.1:5057/api/interpreter", "OSRM_URL": "http://127.0.0.1:5057",
                   "WIKI_URL": "http://127.0.0.1:5057", "LIVE_CROWD_TOKEN": "sensor-secret", "SECRET_KEY": "test-secret", "OVERPASS_RETRY_DELAY": "0"})
for k in ("GEMINI_API_KEY", "OPENAI_API_KEY", "GOOGLE_API_KEY"): os.environ.pop(k, None)
from tests import mock_services as ms
ms.start(5057)
from backend import cache, db
cache._conn = sqlite3.connect(":memory:", check_same_thread=False)
cache._conn.execute("CREATE TABLE cache (key TEXT PRIMARY KEY, value TEXT NOT NULL, fetched_at REAL NOT NULL)")
tmp = tempfile.mkdtemp(); from pathlib import Path; db.DB_PATH = Path(tmp) / "t.db"
import api
ok = 0
def check(name, cond, extra=""):
    global ok; print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if extra and not cond else "")); ok += bool(cond)
c = api.app.test_client()
J = lambda r: r.get_json()
r = c.get("/api/health"); check("health ok, chat not configured", r.status_code == 200 and J(r)["chat_available"] is False)
st = J(c.get("/api/status")); check("status: no key -> how_to_enable shown", st["ai_assistant"]["configured"] is False and "GEMINI_API_KEY" in st["ai_assistant"]["how_to_enable"])
r = c.get("/api/destinations"); d = J(r)
check("destinations: 8 real destinations with coords + wiki text/image/source", r.status_code == 200 and len(d["destinations"]) == 8 and all(x["description"] and x["image"] and x["description_source"]["url"] for x in d["destinations"]))
check("destinations: no dataset-profile names leaked", "Coastal Arc" not in json.dumps(d) and "dataset_profile" not in json.dumps(d))
ms.STATE["mode"] = {"wiki_down"}; cache._conn.execute("DELETE FROM cache"); r = c.get("/api/destinations/goa"); g = J(r)
check("destination: wiki down -> 'info unavailable' not invented text", r.status_code == 200 and g["description"] is None and g["info_available"] is False)
ms.STATE["mode"] = set()
check("unknown destination -> 404", c.get("/api/weather?destination=zz").status_code == 404)
w = J(c.get("/api/weather?destination=goa")); check("weather route: values + source + update time", w["current"]["temperature_c"] == 31.2 and w["source"].startswith("Open-Meteo") and w["fetched_at"])
ms.STATE["mode"] = {"weather_down"}; cache._conn.execute("DELETE FROM cache"); r = c.get("/api/weather?destination=goa")
check("weather outage -> 502 with unavailable flag (no crash)", r.status_code == 502 and J(r)["unavailable"] is True); ms.STATE["mode"] = set()
p = J(c.get("/api/places?destination=goa&category=attractions")); check("places: attractions with wiki info + OSM source", p["count"] == 5 and any(i.get("wiki") for i in p["items"]) and "OpenStreetMap" in p["source"])
check("places: bad category -> 400", c.get("/api/places?destination=goa&category=casinos").status_code == 400)
h = J(c.get("/api/places?destination=goa&category=hotels"))["items"][0]; check("hotels: no invented price/rating/reviews", not any(k in h for k in ("price", "rating", "reviews")))
rt = J(c.get("/api/route?destination=goa&from_q=Pune")); check("route from place name (geocode + OSRM)", rt["distance_km"] == 449.3 and rt["from"]["lat"] == 18.5196 and rt["geometry"])
check("route: unknown start -> 404", c.get("/api/route?destination=goa&from_q=Zzzzville").status_code == 404)
a = J(c.get("/api/alerts?destination=goa")); check("alerts: weather advisories + unavailable topics + official links", len(a["weather_advisories"]) >= 4 and len(a["unavailable"]) == 3 and a["official_links"])
em = J(c.get("/api/emergency?destination=goa")); nums = {n["number"] for n in em["numbers"]}
check("emergency: official numbers with sources", {"112", "100", "101", "102", "1363", "1091"} <= nums and all(n["source"].startswith("http") for n in em["numbers"]))
check("emergency: nearby hospitals/police/pharmacies from OSM", len(em["nearby"]["hospitals"]["items"]) == 2 and len(em["nearby"]["police"]["items"]) == 1)
# ---- crowd: estimate vs live
cr = J(c.get("/api/crowd?destination=goa&month=11"))
check("crowd: estimate labelled as AI estimate, live unavailable message", cr["live_available"] is False and cr["live"] is None and cr["message"] == "Live crowd data is currently unavailable. Showing an AI-based estimated crowd risk." and cr["estimate"]["risk_level"] in ("Low", "Medium", "High"))
check("crowd: estimate note says it is not a count of people; profile stand-in named", "not a count of people" in cr["estimate_note"] and cr["estimate"]["profile"]["name"] == "Coastal Arc")
check("crowd: history + model quality reported", len(cr["history"]["avg_arrivals"]) == 12 and 0 < cr["model"]["high_recall"] < 1 and cr["model"]["calibration_error"] < 0.2)
check("live-crowd POST without token -> 401", c.post("/api/live-crowd", json={"destination": "goa", "level": "High", "source": "gate sensor"}).status_code == 401)
hdr = {"X-API-Token": "sensor-secret"}
check("live-crowd POST: bad level rejected", c.post("/api/live-crowd", json={"destination": "goa", "level": "Packed", "source": "s"}, headers=hdr).status_code == 400)
check("live-crowd POST: valid reading stored", c.post("/api/live-crowd", json={"destination": "goa", "level": "High", "count": 1800, "source": "Gate counter A"}, headers=hdr).status_code == 201)
cr = J(c.get("/api/crowd?destination=goa&month=11")); check("crowd: live reading shown, labelled with source+time, estimate still separate", cr["live_available"] and cr["live"]["level"] == "High" and cr["live"]["source"] == "Gate counter A" and cr["message"] is None and cr["estimate"])
db.add_live_crowd("dest:jaipur", "Low", None, "old sensor", "2020-01-01T00:00:00Z")
check("crowd: old reading is ignored (stale)", J(c.get("/api/crowd?destination=jaipur&month=11"))["live_available"] is False)
# ---- accounts, saved, reviews, security
check("write from another origin blocked", c.post("/api/auth/register", json={}, headers={"Origin": "http://evil.example"}).status_code == 403)
check("register: weak password rejected", c.post("/api/auth/register", json={"email": "a@b.co", "name": "A", "password": "short"}).status_code == 400)
r = c.post("/api/auth/register", json={"email": "Asha@Example.com", "name": "Asha Patil", "password": "correct horse"}); check("register ok + signed in", r.status_code == 201 and J(c.get("/api/auth/me"))["user"]["email"] == "asha@example.com")
check("register: duplicate email -> 409", c.post("/api/auth/register", json={"email": "asha@example.com", "name": "X", "password": "another long pw"}).status_code == 409)
c.post("/api/auth/logout"); check("logout", J(c.get("/api/auth/me"))["user"] is None)
check("saved needs sign-in", c.get("/api/me/saved").status_code == 401)
check("login: wrong password", c.post("/api/auth/login", json={"email": "asha@example.com", "password": "nope nope nope"}).status_code == 401)
check("login ok", c.post("/api/auth/login", json={"email": "asha@example.com", "password": "correct horse"}).status_code == 200)
check("save destination", c.put("/api/me/saved-destinations/goa").status_code == 200 and c.put("/api/me/saved-destinations/zz").status_code == 404)
check("save a real place (OSM id)", c.put("/api/me/saved-places", json={"place_key": "osm:node/11", "name": "Hotel Sea View", "category": "hotels", "dest_id": "goa"}).status_code == 200)
check("save place: junk key rejected", c.put("/api/me/saved-places", json={"place_key": "<script>"}).status_code == 400)
tid = J(c.post("/api/me/itineraries", json={"title": "Goa 3 days", "payload": {"days": [1, 2, 3]}}))["id"]
sv = J(c.get("/api/me/saved")); check("saved overview", sv["destinations"] == ["goa"] and sv["places"][0]["name"] == "Hotel Sea View" and sv["itineraries"][0]["title"] == "Goa 3 days")
check("itinerary round-trips", J(c.get(f"/api/me/itineraries/{tid}"))["payload"] == {"days": [1, 2, 3]})
check("reviews: none yet -> honest message", J(c.get("/api/reviews?place=dest:goa"))["note"].startswith("No reviews yet"))
check("review: too short rejected", c.post("/api/reviews", json={"place": "dest:goa", "rating": 5, "text": "ok"}).status_code == 400)
check("review: rating 7 rejected", c.post("/api/reviews", json={"place": "dest:goa", "rating": 7, "text": "Lovely beaches and food"}).status_code == 400)
r = c.post("/api/reviews", json={"place": "dest:goa", "rating": 4, "text": "Lovely beaches and great seafood."}); check("review posted", r.status_code == 201)
check("review: duplicate by same user -> 409", c.post("/api/reviews", json={"place": "dest:goa", "rating": 5, "text": "Trying to review twice"}).status_code == 409)
rv = J(c.get("/api/reviews?place=dest:goa")); check("reviews: real data only, author first name, source label", rv["count"] == 1 and rv["average"] == 4.0 and rv["reviews"][0]["author"] == "Asha" and rv["reviews"][0]["mine"] and "community" in rv["source"])
check("review on unknown place -> 404", c.post("/api/reviews", json={"place": "dest:atlantis", "rating": 5, "text": "Great place to visit"}).status_code == 404)
c2 = api.app.test_client(); c2.post("/api/auth/register", json={"email": "ravi@example.com", "name": "Ravi K", "password": "second user pw"})
check("other user cannot delete my review", c2.delete(f"/api/reviews/{rv['reviews'][0]['id']}").status_code == 404)
check("other user cannot read my itinerary", c2.get(f"/api/me/itineraries/{tid}").status_code == 404)
check("review edit by owner", c.put(f"/api/reviews/{rv['reviews'][0]['id']}", json={"rating": 5, "text": "Even better the second time!"}).status_code == 200)
for i in range(8):   # brute-force limiter
    last = c2.post("/api/auth/login", json={"email": "ravi@example.com", "password": f"bad{i}"}).status_code
check("login limiter kicks in", c2.post("/api/auth/login", json={"email": "ravi@example.com", "password": "bad9"}).status_code == 429)
# ---- ML endpoints still work, old fake endpoints gone
pr = J(c.get("/api/predict?destination=goa&month=11")); check("predict: calibrated risk + probabilities sum to 1", abs(sum(pr["risk_probabilities"].values()) - 1) < 0.01 and pr["risk_level"] in pr["risk_probabilities"])
ex = J(c.get("/api/explore?month=11")); check("explore: crowd only, no dataset budgets", len(ex["destinations"]) == 8 and "budget" not in ex["destinations"][0] and "profile" in ex["destinations"][0])
fc = J(c.get("/api/forecast?destination=goa&months=6")); check("forecast works", len(fc["forecast"]) >= 6 and fc["summary"]["total"] > 0)
xp = J(c.get("/api/explain?destination=goa&month=12")); check("explain works with calibrated risk", abs(sum(x["effect"] for x in xp["risk"]["contributions"]) - (xp["risk"]["probability"] - xp["risk"]["average_probability"])) < 0.01)
check("fake-hotel endpoint removed", c.get("/api/hospitality").status_code == 404)
dash = c.get("/api/dashboard?destination=all&months=6"); check("dashboard works", dash.status_code == 200)
check("no CORS wildcard header", "Access-Control-Allow-Origin" not in c.get("/api/health").headers)
ev = J(c.get("/api/status"))["env"]
check("status: tells where .env is expected and which keys were found (never the keys)", ev["path"].endswith(".env") and ev["gemini_key_detected"] is False and ev["openai_key_detected"] is False and isinstance(ev["file_found"], bool))
ms.STATE["mode"] = {"overpass_remark"}; r = c.get("/api/places?destination=jaipur&category=restaurants")
check("places route: busy OpenStreetMap -> 502 with the reason (not an empty 200)", r.status_code == 502 and "too busy" in J(r)["detail"] and J(r)["unavailable"] is True)
ms.STATE["mode"] = set(); r = c.get("/api/places?destination=jaipur&category=restaurants&refresh=1")
check("places route: Try again (refresh=1) works once the service recovers", r.status_code == 200 and J(r)["count"] == 2)
print(f"\n{ok} checks passed")
