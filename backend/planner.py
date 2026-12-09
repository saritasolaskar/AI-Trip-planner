"""Trip planner. The itinerary is built from REAL places (OpenStreetMap), real weather (Open-Meteo)
and real routing (OSRM). It works without any AI key. The budget uses clearly labelled, editable
assumptions (data/assumptions.json): it is an estimate, never a quote or a booking price."""
import json
import math
from datetime import date, datetime, timedelta, timezone

from . import config as C
from . import destinations as DEST
from . import llm, places, routing, weather, wiki
from .destinations import haversine_km
from .http import UpstreamError

TIERS = ("Budget", "Mid-range", "Luxury")
MODES = ("Road (own/shared car)", "Bus", "Train (sleeper to 3AC)", "Flight (economy)")
INTERESTS = ("nature", "adventure", "heritage", "relaxation", "food")
STOPS_PER_DAY = 3
ROAD_FACTOR = 1.3            # straight-line -> rough road distance inside a city (assumption)
LOCAL_KMH = 25               # average local speed (assumption)
MINUTES_AT_STOP = 60         # time spent at each attraction (assumption)


def assumptions():
    return json.loads((C.DATA_DIR / "assumptions.json").read_text(encoding="utf-8"))


def validate(b):
    """Returns (clean, error)."""
    d = DEST.get(str(b.get("destination", "")))
    if not d:
        return None, "Please choose a destination."
    try:
        days, trav = int(b.get("days")), int(b.get("travellers"))
        start = datetime.strptime(str(b.get("start_date")), "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None, "Please enter valid dates, days and number of travellers."
    if not 1 <= days <= 10:
        return None, "Days must be between 1 and 10."
    if not 1 <= trav <= 12:
        return None, "Travellers must be between 1 and 12."
    if start < date.today() or start > date.today() + timedelta(days=365):
        return None, "Choose a start date from today up to one year ahead."
    tier = b.get("tier", "Mid-range")
    mode = b.get("mode", MODES[0])
    if tier not in TIERS:
        return None, "Unknown travel style."
    if mode not in MODES:
        return None, "Unknown travel type."
    interests = [i for i in (b.get("interests") or []) if i in INTERESTS]
    budget = b.get("budget_total")
    if budget not in (None, ""):
        try:
            budget = float(budget)
        except (TypeError, ValueError):
            return None, "Budget must be a number."
        if not 0 < budget <= 10_000_000:
            return None, "Budget must be a positive amount."
    else:
        budget = None
    return {"dest": d, "days": days, "travellers": trav, "start": start, "tier": tier, "mode": mode, "interests": interests,
            "budget": budget, "start_text": str(b.get("start_text", "")).strip()[:80]}, None


def _select_stops(items, interests, n):
    if not items:
        return []
    want = set().union(*(places.INTEREST_TAGS[i] for i in interests if i in places.INTEREST_TAGS)) if interests else set()
    scored = sorted(items, key=lambda it: (0 if it["kind"] in want else 1,))   # stable: keeps the existing quality rank
    return scored[:n]


def _order(stops):
    """Nearest-neighbour path so consecutive stops are close together."""
    if len(stops) < 3:
        return stops
    left = list(stops)
    cur = min(left, key=lambda s: s["distance_km"])
    path = [cur]
    left.remove(cur)
    while left:
        cur = min(left, key=lambda s: haversine_km(path[-1]["lat"], path[-1]["lon"], s["lat"], s["lon"]))
        path.append(cur)
        left.remove(cur)
    return path


def _nearest(items, lat, lon, used):
    pool = [i for i in items if i["id"] not in used]
    return min(pool, key=lambda i: haversine_km(lat, lon, i["lat"], i["lon"])) if pool else None


def _stay_class(h):
    try:
        stars = float(h["stars"]) if h.get("stars") else None
    except ValueError:
        stars = None
    if h["kind"] == "resort" or (stars and stars >= 4):
        return "Luxury"
    if h["kind"] in ("hostel", "guest_house") or (stars and stars <= 2):
        return "Budget"
    return "Mid-range"


def _brief(it, kind):
    keys = ("id", "name", "kind", "lat", "lon", "osm_url", "website", "phone", "opening_hours", "address", "cuisine", "stars", "amenities")
    out = {k: it.get(k) for k in keys}
    out["accessibility"] = it.get("accessibility")
    if kind == "stop":
        out.update({"fee": it.get("fee"), "charge": it.get("charge"), "wiki": it.get("wiki")})
    return out


def build_budget(p, distance_km, flight_km, a):
    tier, trav, days = p["tier"], p["travellers"], p["days"]
    nights = max(days - 1, 0)
    rooms = math.ceil(trav / a["people_per_room"])
    lines = []
    mode_rate = a["transport_per_km_per_person"][p["mode"]]
    km = flight_km if p["mode"].startswith("Flight") else distance_km
    if km:
        lines.append({"key": "transport", "label": "Travel to the destination and back", "amount": round(km * mode_rate * trav * 2),
                      "basis": f"{round(km)} km x 2 (return) x {trav} traveller(s) x ₹{mode_rate}/km ({p['mode']}, assumption)"})
    else:
        lines.append({"key": "transport", "label": "Travel to the destination and back", "amount": None,
                      "basis": "Enter your starting place to estimate this."})
    loc = a["local_transport_per_day_per_person"][tier]
    lines.append({"key": "local", "label": "Local transport", "amount": loc * days * trav,
                  "basis": f"₹{loc} per person per day x {days} day(s) x {trav} (assumption)"})
    stay = a["stay_per_room_per_night"][tier]
    lines.append({"key": "stay", "label": "Accommodation", "amount": stay * nights * rooms,
                  "basis": f"₹{stay} per room per night x {nights} night(s) x {rooms} room(s) (assumption; real prices differ, check the hotel)"})
    food = a["food_per_person_per_day"][tier]
    lines.append({"key": "food", "label": "Food", "amount": food * days * trav, "basis": f"₹{food} per person per day x {days} x {trav} (assumption)"})
    sight = a["sightseeing_per_person_per_day"][tier]
    lines.append({"key": "sightseeing", "label": "Sightseeing and entry tickets", "amount": sight * days * trav,
                  "basis": f"₹{sight} per person per day x {days} x {trav} (assumption; actual fees vary, see each place)"})
    sub = sum(l["amount"] for l in lines if l["amount"] is not None)
    other = round(sub * a["other_share_of_total"])
    lines.append({"key": "other", "label": "Other and unexpected expenses", "amount": other,
                  "basis": f"{round(a['other_share_of_total'] * 100)}% of the costs above (assumption)"})
    total = sub + other
    out = {"lines": lines, "total": total, "per_person": round(total / trav), "currency": "INR",
           "complete": all(l["amount"] is not None for l in lines),
           "disclaimer": "Estimates from adjustable assumptions (data/assumptions.json). They are NOT quotes, fares or booking prices. Check real prices before you pay."}
    if not out["complete"]:
        out["note"] = "The total leaves out the travel cost until you enter a starting place."
    if p["budget"]:
        diff = p["budget"] - total
        out["comparison"] = {"budget": p["budget"], "difference": round(diff), "status": "within" if diff >= 0 else "over",
                             "percent_of_budget": round(total / p["budget"] * 100)}
    return out


def savings(p, distance_km, flight_km, a, base_total):
    tips = []
    tiers = list(TIERS)
    if p["tier"] != tiers[0]:
        q = dict(p, tier=tiers[tiers.index(p["tier"]) - 1])
        t = build_budget(q, distance_km, flight_km, a)["total"]
        tips.append((base_total - t, f"Choose the {q['tier']} travel style (stay, food and local transport): about ₹{round(base_total - t):,} less."))
    if p["days"] > 1:
        q = dict(p, days=p["days"] - 1)
        t = build_budget(q, distance_km, flight_km, a)["total"]
        tips.append((base_total - t, f"Shorten the trip by one day: about ₹{round(base_total - t):,} less."))
    if (distance_km or flight_km) and p["mode"] != MODES[2]:
        q = dict(p, mode=MODES[2])
        t = build_budget(q, distance_km, flight_km or distance_km, a)["total"]
        if base_total - t > 0:
            tips.append((base_total - t, f"Go by train instead of {p['mode'].split(' (')[0].lower()}: about ₹{round(base_total - t):,} less (if a train runs on your route; check IRCTC)."))
    if p["travellers"] >= 2 and p["tier"] != "Budget":
        tips.append((0, "Share rooms (2 per room is assumed) and look for guest houses or homestays near the sights."))
    tips.sort(key=lambda x: -x[0])
    return [t for _, t in tips][:4]


def plan(b, deps):
    p, err = validate(b)
    if err:
        raise ValueError(err)
    d, a = p["dest"], assumptions()
    sources, warnings = [], []

    def src(label, url=None, at=None):
        if not any(s["label"] == label for s in sources):
            sources.append({"label": label, "url": url, "fetched_at": at})

    # ---- route from the starting place ----
    route = start = None
    if b.get("start_lat") not in (None, "") and b.get("start_lon") not in (None, ""):
        try:
            start = {"lat": float(b["start_lat"]), "lon": float(b["start_lon"]), "label": p["start_text"] or "your location"}
        except ValueError:
            start = None
    elif p["start_text"]:
        try:
            g = routing.geocode(p["start_text"])
        except UpstreamError:
            g = []
            warnings.append("The place-name search is unavailable, so the travel cost could not be estimated.")
        if g:
            start = {"lat": g[0]["lat"], "lon": g[0]["lon"], "label": ", ".join(filter(None, [g[0]["name"], g[0]["region"]]))}
        elif not warnings:
            warnings.append(f"Could not find the starting place \"{p['start_text']}\". Try a nearby city name.")
    flight_km = None
    if start:
        route = routing.route(start["lat"], start["lon"], d["lat"], d["lon"])
        route["from"] = start
        flight_km = round(haversine_km(start["lat"], start["lon"], d["lat"], d["lon"]))
        src(route["source"], None, route.get("fetched_at"))

    # ---- weather for the trip dates ----
    wx = {"available": False, "days": [], "note": None}
    try:
        w = weather.get_weather(d, days=16)
        by_date = {x["date"]: x for x in w["daily"]}
        for i in range(p["days"]):
            ds = (p["start"] + timedelta(days=i)).isoformat()
            if ds in by_date:
                wx["days"].append(by_date[ds])
        wx.update(available=bool(wx["days"]), source=w["source"], updated=w["fetched_at"],
                  advisories=[x for x in w["advisories"] if x["date"] in {y["date"] for y in wx["days"]}])
        if len(wx["days"]) < p["days"]:
            wx["note"] = "Forecasts only reach about 16 days ahead, so some trip days have no weather forecast yet. Check again closer to the date."
        src("Open-Meteo (weather)", "https://open-meteo.com", w["fetched_at"])
    except UpstreamError:
        wx["note"] = "Weather data is currently unavailable."
    wx_by = {x["date"]: x for x in wx["days"]}

    # ---- real attractions, restaurants, hotels ----
    def fetch(cat, limit):
        try:
            items, meta = places.get_places(d, cat, None, limit)
            src("OpenStreetMap contributors (Overpass API)", "https://www.openstreetmap.org/copyright", meta["fetched_at"])
            return items
        except UpstreamError:
            warnings.append(f"OpenStreetMap could not be reached for {cat}.")
            return None

    attractions = fetch("attractions", 60)
    restaurants = fetch("restaurants", 60) or []
    hotels = fetch("hotels", 60) or []
    want = STOPS_PER_DAY * p["days"]
    chosen = _order(_select_stops(attractions or [], p["interests"], want))
    if chosen:
        places.add_wikipedia(chosen, 8)
        src("Wikipedia (descriptions)", "https://en.wikipedia.org", None)

    itinerary, used_food = [], set()
    for i in range(p["days"]):
        ds = (p["start"] + timedelta(days=i)).isoformat()
        day_stops = chosen[i * STOPS_PER_DAY:(i + 1) * STOPS_PER_DAY]
        stops, prev = [], None
        for s in day_stops:
            e = _brief(s, "stop")
            if prev:
                km = round(haversine_km(prev["lat"], prev["lon"], s["lat"], s["lon"]) * ROAD_FACTOR, 1)
                e["leg_km"], e["leg_min"] = km, round(km / LOCAL_KMH * 60)
            stops.append(e)
            prev = s
        day = {"day": i + 1, "date": ds, "weather": wx_by.get(ds), "stops": stops, "lunch": None, "dinner": None,
               "visit_minutes": len(stops) * MINUTES_AT_STOP + sum(x.get("leg_min", 0) for x in stops)}
        if day_stops and restaurants:
            mid, last = day_stops[len(day_stops) // 2], day_stops[-1]
            lunch = _nearest(restaurants, mid["lat"], mid["lon"], used_food)
            if lunch:
                used_food.add(lunch["id"])
                day["lunch"] = _brief(lunch, "food")
            dinner = _nearest(restaurants, last["lat"], last["lon"], used_food)
            if dinner:
                used_food.add(dinner["id"])
                day["dinner"] = _brief(dinner, "food")
        itinerary.append(day)

    # ---- where to stay (real hotels; classes are approximate, prices unavailable) ----
    centre = (sum(s["lat"] for s in chosen) / len(chosen), sum(s["lon"] for s in chosen) / len(chosen)) if chosen else (d["lat"], d["lon"])
    pool = [h for h in hotels if _stay_class(h) == p["tier"]] or hotels
    pool = sorted(pool, key=lambda h: haversine_km(centre[0], centre[1], h["lat"], h["lon"]))[:5]
    stay = {"options": [dict(_brief(h, "stay"), approx_class=_stay_class(h)) for h in pool],
            "note": "Real hotels listed in OpenStreetMap, closest to your sightseeing. Price: information unavailable. Class is a rough guess from OpenStreetMap tags. Check the hotel's own website or a booking provider for prices and availability."}

    budget = build_budget(p, route["distance_km"] if route else None, flight_km, a)
    if route and route["approximate"] and not p["mode"].startswith("Flight"):
        budget["note"] = ((budget.get("note", "") + " ").strip() + " The travel cost uses a straight-line distance because the routing service was unavailable; the real road distance is longer.")
    tips = savings(p, route["distance_km"] if route else None, flight_km, a, budget["total"])

    crowd = deps["crowd"](d["id"], p["start"].month)
    out = {
        "destination": {"id": d["id"], "name": d["name"], "state": d["state"], "lat": d["lat"], "lon": d["lon"]},
        "inputs": {"start_place": p["start_text"] or None, "start_date": p["start"].isoformat(), "days": p["days"], "travellers": p["travellers"],
                   "tier": p["tier"], "mode": p["mode"], "interests": p["interests"], "budget_total": p["budget"]},
        "route": route, "weather": wx, "crowd": crowd,
        "crowd_note": "AI-based estimated crowd risk from historical patterns, not a live count." if crowd else None,
        "itinerary": itinerary,
        "itinerary_note": (None if chosen else "Attraction data is currently unavailable, so no sightseeing list could be built."),
        "timing_assumptions": f"Local travel is estimated at {LOCAL_KMH} km/h over {ROAD_FACTOR}x the straight-line distance, with about {MINUTES_AT_STOP} minutes at each place (assumptions).",
        "stay": stay, "budget": budget, "savings": tips, "warnings": warnings, "sources": sources,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "ai_summary": None, "ai_summary_error": None,
    }
    if llm.configured():
        facts = {"destination": d["name"], "dates": [p["start"].isoformat(), days_end(p)], "travellers": p["travellers"], "style": p["tier"],
                 "crowd_estimate": crowd and {"risk": crowd["risk_level"], "period": crowd["period"]},
                 "weather": [{k: x[k] for k in ("date", "summary", "temp_min_c", "temp_max_c", "rain_mm")} for x in wx["days"]],
                 "days": [{"day": x["day"], "stops": [s["name"] for s in x["stops"]]} for x in itinerary],
                 "estimated_total_inr": budget["total"], "budget_inr": p["budget"]}
        sysmsg = ("You write a short, friendly overview (under 120 words) of a trip plan for a traveller in India, then 3 practical tips. "
                  "Use ONLY the facts in the JSON the user sends: never add places, prices, hours, or live facts that are not in it. "
                  "Say crowd levels are AI estimates and costs are rough estimates. Plain text, '-' bullets for the tips, no headings.")
        try:
            out["ai_summary"] = llm.generate(sysmsg, [{"role": "user", "content": json.dumps(facts, ensure_ascii=False)}], max_tokens=700)["text"]
        except llm.LLMError as e:
            out["ai_summary_error"] = str(e)
    return out


def days_end(p):
    return (p["start"] + timedelta(days=p["days"] - 1)).isoformat()
