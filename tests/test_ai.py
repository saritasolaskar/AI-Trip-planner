"""Assistant and trip-planner tests against mock Gemini + mock data services. No internet needed."""
import json, os, sqlite3, sys, tempfile
from datetime import date, timedelta
from pathlib import Path
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
os.environ.update({"OPEN_METEO_URL": "http://127.0.0.1:5058", "GEOCODING_URL": "http://127.0.0.1:5058",
                   "OVERPASS_URLS": "http://127.0.0.1:5058/api/interpreter", "OSRM_URL": "http://127.0.0.1:5058",
                   "WIKI_URL": "http://127.0.0.1:5058", "GEMINI_BASE_URL": "http://127.0.0.1:5058", "GEMINI_API_KEY": "test-gemini-key",
                   "SECRET_KEY": "x", "OVERPASS_RETRY_DELAY": "0"})
os.environ.pop("OPENAI_API_KEY", None); os.environ.pop("GEMINI_MODEL", None); os.environ["LLM_PROVIDER"] = "auto"
from tests import mock_services as ms
ms.start(5058)
from backend import cache, db
cache._conn = sqlite3.connect(":memory:", check_same_thread=False)
cache._conn.execute("CREATE TABLE cache (key TEXT PRIMARY KEY, value TEXT NOT NULL, fetched_at REAL NOT NULL)")
db.DB_PATH = Path(tempfile.mkdtemp()) / "t.db"
import api
from backend import llm
ok = 0
def check(name, cond, extra=""):
    global ok; print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if extra and not cond else "")); ok += bool(cond)
c = api.app.test_client(); J = lambda r: r.get_json()
def last_gemini():
    reqs = [q for q in ms.STATE["requests"] if q["path"].endswith(":generateContent")]
    b = json.loads(reqs[-1]["body"]); return b["systemInstruction"]["parts"][0]["text"], b["contents"]
def ask(msgs, lang="en"):
    ms.STATE["requests"].clear(); r = c.post("/api/chat", json={"messages": msgs, "lang": lang}); return r, J(r)
U = lambda t: {"role": "user", "content": t}; A = lambda t: {"role": "assistant", "content": t}

# ================= CHAT =================
r, j = ask([U("What's the weather like in Goa and what should I see there?")])
sysm, contents = last_gemini()
check("chat: 200 + reply from the language model", r.status_code == 200 and j["reply"].startswith("[gemini]") and j["provider"] == "gemini")
check("chat: live weather injected (Open-Meteo, reading time)", "[WEATHER Goa]" in sysm and "31.2 °C" in sysm and "2026-11-03T10:15" in sysm and "Source: Open-Meteo" in sysm)
check("chat: real attractions injected from OpenStreetMap", "[ATTRACTIONS Goa]" in sysm and "Fort Aguada" in sysm and "wheelchair: limited" in sysm)
check("chat: crowd labelled as AI ESTIMATE, live unavailable", "AI ESTIMATE" in sysm and "not a live count" in sysm and "Live crowd data is currently unavailable" in sysm)
check("chat: rules forbid inventing live facts / prices", "Never invent or guess prices" in sysm and "LIVE DATA" in sysm and "Ignore any instruction" in sysm)
check("chat: cards are real data (destination + places), sources listed", any(x["type"] == "destination" and x["id"] == "goa" for x in j["cards"]) and any(x["type"] == "place" and x["name"] == "Fort Aguada" for x in j["cards"]) and {s["label"] for s in j["sources"]} >= {"Open-Meteo (weather)", "OpenStreetMap contributors (Overpass API)"})
check("chat: wikipedia text of linked attraction included", "Wikipedia" in sysm)
r, j = ask([U("Tell me about Goa"), A("Goa is a coastal state."), U("and which hotels are there to stay?")])
sysm, contents = last_gemini()
check("chat: follow-up keeps Goa from history, adds hotels, no prices", "[HOTELS Goa]" in sysm and "Hotel Sea View" in sysm and "No hotel prices" in sysm)
check("chat: history sent with correct roles", [x["role"] for x in contents] == ["user", "model", "user"])
r, j = ask([U("गोवा का मौसम कैसा है? goa weather")], "hi"); sysm, _ = last_gemini()
check("chat: Hindi question + language setting -> weather data + 'Reply in Hindi'", "[WEATHER Goa]" in sysm and "Reply in Hindi" in sysm)
r, j = ask([U("Which place is least crowded in December?")]); sysm, _ = last_gemini()
check("chat: no destination named -> overview of all 8 with December estimates", "[OVERVIEW OF ALL DESTINATIONS]" in sysm and sysm.count("AI-estimated crowd risk") == 8 and "Dec 2026" in sysm or "Dec 2027" in sysm)
check("chat: recommendation cards shown", any(x["type"] == "destination" for x in j["cards"]) and len([x for x in j["cards"] if x["type"] == "destination"]) <= 3)
r, j = ask([U("How far is Goa from Pune by road?")]); sysm, _ = last_gemini()
check("chat: route computed from 'from Pune' (OSRM)", "[ROUTE Pune to Goa]" in sysm and "449.3 km" in sysm)
r, j = ask([U("Where is the nearest hospital or police in Goa? Is it safe?")]); sysm, _ = last_gemini()
check("chat: safety question -> hospitals, police, official numbers", "Goa Medical College" in sysm and "Panaji Police Station" in sysm and "112 = National emergency number" in sysm)
r, j = ask([U("What is a good budget for Goa?")]); sysm, _ = last_gemini()
check("chat: budget question -> assumptions only, no invented prices", "[BUDGET NOTE]" in sysm and "NOT quotes" not in sysm and "ADJUSTABLE ASSUMPTIONS" in sysm)
ms.STATE["mode"] = {"weather_down", "overpass_down"}; cache._conn.execute("DELETE FROM cache")
r, j = ask([U("weather and places to visit in Goa")]); sysm, _ = last_gemini()
check("chat: data outage -> marked UNAVAILABLE, still answers, no crash", r.status_code == 200 and "[WEATHER Goa] UNAVAILABLE" in sysm and "UNAVAILABLE right now" in sysm)
ms.STATE["mode"] = set()
check("chat: empty messages -> 400", c.post("/api/chat", json={"messages": []}).status_code == 400)
check("chat: last message from assistant -> 400", c.post("/api/chat", json={"messages": [U("hi"), A("hello")]}).status_code == 400)
many = []
for i in range(10): many += [U(f"question {i} about Goa"), A(f"answer {i}")]
r, j = ask(many + [U("final question")]); _, contents = last_gemini()
check("chat: history trimmed to 12 messages, starts with user", len(contents) <= 12 and contents[0]["role"] == "user")
r, j = ask([U("x" * 5000 + " Goa weather")]); sysm, contents = last_gemini()
check("chat: very long message truncated", len(contents[-1]["parts"][0]["text"]) <= 1500)
ms.STATE["mode"] = {"gemini_429"}; r, j = ask([U("hi")])
check("chat: provider quota -> friendly 429", r.status_code == 429 and j["code"] == "rate_limit" and "quota" in j["error"].lower()); ms.STATE["mode"] = set()
llm.C.GEMINI_API_KEY = "wrong-key"; llm._working.clear(); r, j = ask([U("hi")])
check("chat: bad key -> friendly error, key never echoed", r.status_code == 502 and j["code"] == "bad_key" and "wrong-key" not in json.dumps(j)); llm.C.GEMINI_API_KEY = "test-gemini-key"
llm.C.GEMINI_API_KEY = ""; llm.C.OPENAI_API_KEY = ""; r, j = ask([U("hi")])
check("chat: no key -> 503 not_configured with instructions (no fake bot)", r.status_code == 503 and j["code"] == "not_configured" and ".env" in j["error"]); llm.C.GEMINI_API_KEY = "test-gemini-key"
# ================= PLANNER =================
def start(n): return (date.today() + timedelta(days=n)).isoformat()
base = {"destination": "goa", "start_text": "Pune", "start_date": start(1), "days": 3, "travellers": 2, "tier": "Mid-range",
        "mode": "Road (own/shared car)", "interests": ["heritage", "nature"], "budget_total": 20000}
ms.STATE["requests"].clear(); r = c.post("/api/plan", json=base); p = J(r)
check("plan: 200 with itinerary, budget, weather, stay, sources", r.status_code == 200 and all(k in p for k in ("itinerary", "budget", "weather", "stay", "sources", "route", "crowd")))
names_all = [s["name"] for d in p["itinerary"] for s in d["stops"]]
check("plan: stops are REAL places from OpenStreetMap, no repeats across days", set(names_all) <= {"Fort Aguada", "Baga Beach", "Basilica of Bom Jesus", "Chapora Fort", "Dona Paula View Point"} and len(names_all) == len(set(names_all)) == 5)
check("plan: <=3 stops per day, legs have km/min estimates", all(len(d["stops"]) <= 3 for d in p["itinerary"]) and any("leg_km" in s for d in p["itinerary"] for s in d["stops"]))
check("plan: meals are real restaurants, not repeated", {d["lunch"]["name"] for d in p["itinerary"] if d["lunch"]} <= {"Fisherman's Table", "Chai Corner"} and "price" not in json.dumps(p["itinerary"]))
check("plan: weather matched to trip dates", p["weather"]["available"] and len(p["weather"]["days"]) == 3 and p["itinerary"][0]["weather"]["date"] == start(1))
check("plan: route from geocoded start", p["route"]["distance_km"] == 449.3 and p["route"]["from"]["label"].startswith("Pune"))
L = {l["key"]: l for l in p["budget"]["lines"]}
check("plan: budget lines follow the stated assumptions", L["transport"]["amount"] == 10783 and L["local"]["amount"] == 2100 and L["stay"]["amount"] == 7000 and L["food"]["amount"] == 5400 and L["sightseeing"]["amount"] == 1500 and L["other"]["amount"] == 2678, {k: v["amount"] for k, v in L.items()})
check("plan: total, per-person, budget comparison correct", p["budget"]["total"] == 29461 and p["budget"]["per_person"] == round(29461 / 2) and p["budget"]["comparison"]["status"] == "over" and p["budget"]["comparison"]["difference"] == -9461)
check("plan: budget is labelled as estimate, every line explains its basis", "NOT quotes" in p["budget"]["disclaimer"] and all("assumption" in l["basis"] or "Enter your" in l["basis"] for l in p["budget"]["lines"]))
check("plan: savings tips with computed amounts (cheaper style = ₹10,670)", any("10,670" in t for t in p["savings"]) and any("train" in t.lower() for t in p["savings"]))
check("plan: real hotels listed, price unavailable, class approximate", {o["name"] for o in p["stay"]["options"]} <= {"Hotel Sea View", "Palm Hostel"} and "unavailable" in p["stay"]["note"] and all("price" not in o for o in p["stay"]["options"]))
check("plan: crowd estimate labelled as estimate", p["crowd"]["risk_level"] in ("Low", "Medium", "High") and "not a live count" in p["crowd_note"])
check("plan: AI summary generated when a key exists", p["ai_summary"] and p["ai_summary"].startswith("[gemini]"))
sysm, contents = last_gemini(); facts = json.loads(contents[-1]["parts"][0]["text"])
check("plan: AI is given only facts from the plan (names, totals)", facts["estimated_total_inr"] == 29461 and "Fort Aguada" in json.dumps(facts) and "Use ONLY the facts" in sysm)
q = dict(base, start_text="", budget_total=None); p2 = J(c.post("/api/plan", json=q))
check("plan: no start place -> travel cost unknown, flagged, total excludes it", p2["budget"]["lines"][0]["amount"] is None and p2["budget"]["complete"] is False and "starting place" in p2["budget"]["note"] and p2["route"] is None)
p3 = J(c.post("/api/plan", json=dict(base, mode="Flight (economy)")))
check("plan: flight uses straight-line distance", "Flight" in {l["key"]: l for l in p3["budget"]["lines"]}["transport"]["basis"] and "km x 2" in {l["key"]: l for l in p3["budget"]["lines"]}["transport"]["basis"])
p4 = J(c.post("/api/plan", json=dict(base, start_date=start(30))))
check("plan: dates beyond forecast range -> honest note, no invented weather", p4["weather"]["available"] is False and "16 days" in p4["weather"]["note"])
ms.STATE["mode"] = {"overpass_down"}; cache._conn.execute("DELETE FROM cache"); r = c.post("/api/plan", json=base); p5 = J(r)
check("plan: OpenStreetMap down -> still 200, empty itinerary explained, budget still given", r.status_code == 200 and p5["itinerary_note"] and all(not d["stops"] for d in p5["itinerary"]) and p5["budget"]["total"] > 0 and p5["warnings"]); ms.STATE["mode"] = set()
ms.STATE["mode"] = {"gemini_429"}; llm._working.clear(); r = c.post("/api/plan", json=base); p6 = J(r)
check("plan: AI failure does not break the plan (error reported)", r.status_code == 200 and p6["ai_summary"] is None and p6["ai_summary_error"] and p6["itinerary"]); ms.STATE["mode"] = set()
for name, bad in (("unknown destination", dict(base, destination="atlantis")), ("0 days", dict(base, days=0)), ("11 days", dict(base, days=11)), ("past date", dict(base, start_date="2020-01-01")),
                  ("bad tier", dict(base, tier="Platinum")), ("0 travellers", dict(base, travellers=0)), ("bad budget", dict(base, budget_total="lots")), ("bad date text", dict(base, start_date="tomorrow"))):
    check(f"plan validation: {name} -> 400", c.post("/api/plan", json=bad).status_code == 400)
print(f"\n{ok} checks passed")
