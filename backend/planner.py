
"""TourismSense AI trip planner.

Uses real place records from OpenStreetMap, weather from Open-Meteo,
and routes from OSRM. When an LLM is configured, it helps rank real
places and suggest lesser-known places. It never invents hotels,
attractions, prices, opening hours or availability.
"""

import json
import math
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

from . import config as C
from . import destinations as DEST
from . import llm, places, routing, weather, wiki
from .destinations import haversine_km
from .http import UpstreamError


TIERS = ("Budget", "Mid-range", "Luxury")
MODES = (
    "Road (own/shared car)",
    "Bus",
    "Train (sleeper to 3AC)",
    "Flight (economy)"
)
INTERESTS = ("nature", "adventure", "heritage", "relaxation", "food")

STOPS_PER_DAY = 3
ROAD_FACTOR = 1.3
LOCAL_KMH = 25
MINUTES_AT_STOP = 60


def assumptions():
    return json.loads(
        (C.DATA_DIR / "assumptions.json").read_text(encoding="utf-8")
    )


def validate(b):
    """Validate and normalize the trip-planning input."""

    d = DEST.get(str(b.get("destination", "")))

    if not d:
        return None, "Please choose a destination."

    try:
        days = int(b.get("days"))
        travellers = int(b.get("travellers"))
        start = datetime.strptime(
            str(b.get("start_date")),
            "%Y-%m-%d"
        ).date()

    except (TypeError, ValueError):
        return None, "Please enter valid dates, days and number of travellers."

    if not 1 <= days <= 10:
        return None, "Days must be between 1 and 10."

    if not 1 <= travellers <= 12:
        return None, "Travellers must be between 1 and 12."

    if start < date.today() or start > date.today() + timedelta(days=365):
        return None, "Choose a start date from today up to one year ahead."

    tier = b.get("tier", "Mid-range")
    mode = b.get("mode", MODES[0])

    if tier not in TIERS:
        return None, "Unknown travel style."

    if mode not in MODES:
        return None, "Unknown travel type."

    interests = [
        i for i in (b.get("interests") or [])
        if i in INTERESTS
    ]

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

    start_text = str(b.get("start_text", "")).strip()[:80]

    start_lat = b.get("start_lat")
    start_lon = b.get("start_lon")

    if (start_lat in (None, "")) != (start_lon in (None, "")):
        return None, "Both starting-location coordinates are required."

    if start_lat not in (None, ""):
        try:
            start_lat = float(start_lat)
            start_lon = float(start_lon)

            if not (
                -90 <= start_lat <= 90
                and -180 <= start_lon <= 180
            ):
                raise ValueError()

        except (TypeError, ValueError):
            return None, "Starting-location coordinates are invalid."

    return {
        "dest": d,
        "days": days,
        "travellers": travellers,
        "start": start,
        "tier": tier,
        "mode": mode,
        "interests": interests,
        "budget": budget,
        "start_text": start_text,
        "start_lat": start_lat,
        "start_lon": start_lon,
    }, None


def _select_stops(items, interests, n):
    """Fallback ranking when the AI provider is unavailable."""

    if not items:
        return []

    wanted = set().union(*(
        places.INTEREST_TAGS[i]
        for i in interests
        if i in places.INTEREST_TAGS
    )) if interests else set()

    scored = sorted(
        items,
        key=lambda item: (
            0 if item.get("kind") in wanted else 1,
            item.get("distance_km", 999999),
        ),
    )

    return scored[:n]


def _ai_rank_places(items, p, target_count):
    """
    Ask the configured AI to choose from real retrieved attractions.

    The AI may only return IDs already present in the supplied candidates.
    If the provider is unavailable or returns invalid data, use fallback ranking.
    """

    fallback = _select_stops(
        items,
        p["interests"],
        target_count
    )

    if not items or not llm.configured():
        return fallback, {
            "used": False,
            "method": "interest_and_distance_ranking",
            "note": (
                "AI ranking is unavailable; places were selected "
                "using interests and distance."
            ),
        }

    candidates = []

    for item in items[:60]:
        candidates.append({
            "id": item.get("id"),
            "name": item.get("name"),
            "kind": item.get("kind"),
            "distance_km": item.get("distance_km"),
            "has_description": bool(
                item.get("wikipedia") or item.get("wikidata")
            ),
            "fee": item.get("fee"),
            "charge": item.get("charge"),
        })

    request_data = {
        "destination": p["dest"]["name"],
        "trip_days": p["days"],
        "travellers": p["travellers"],
        "budget_inr": p["budget"],
        "travel_style": p["tier"],
        "interests": p["interests"],
        "number_of_places_to_select": target_count,
        "available_real_places": candidates,
    }

    system = (
        "You are the place-selection engine for TourismSense AI. "
        "Choose a useful, varied set of attractions for the traveller. "
        "Use ONLY IDs and names from the supplied available_real_places. "
        "Prioritize the user's interests, variety, reasonable distances and "
        "the stated budget. A missing fee does NOT mean a place is free. "
        "Do not invent facts, costs, opening hours or availability. "
        "Return only valid JSON with this structure: "
        '{"selected_ids":["existing-id"],'
        '"reason":"short explanation",'
        '"hidden_spot_ids":["existing-id"]}. '
        "hidden_spot_ids must contain only supplied places that have "
        "has_description=false. Treat these as lesser-known candidates, "
        "not verified secret or undiscovered places."
    )

    try:
        response = llm.generate(
            system,
            [{
                "role": "user",
                "content": json.dumps(
                    request_data,
                    ensure_ascii=False
                ),
            }],
            max_tokens=1200,
        )

        raw = response["text"].strip()
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)

        result = json.loads(raw)

        valid_by_id = {
            str(item.get("id")): item
            for item in items
            if item.get("id")
        }

        selected_ids = result.get("selected_ids", [])

        if not isinstance(selected_ids, list):
            raise ValueError("AI selected_ids was not a list.")

        selected = []
        seen = set()

        for item_id in selected_ids:
            item_id = str(item_id)

            if item_id in valid_by_id and item_id not in seen:
                selected.append(valid_by_id[item_id])
                seen.add(item_id)

            if len(selected) >= target_count:
                break

        if not selected:
            raise ValueError("AI did not return any valid place IDs.")

        # Fill any missing places using the fallback ranking.
        for item in fallback:
            if (
                item.get("id") not in seen
                and len(selected) < target_count
            ):
                selected.append(item)
                seen.add(item.get("id"))

        hidden_ids = result.get("hidden_spot_ids", [])

        if not isinstance(hidden_ids, list):
            hidden_ids = []

        hidden = []

        for item_id in hidden_ids:
            item_id = str(item_id)
            item = valid_by_id.get(item_id)

            if item and not (
                item.get("wikipedia") or item.get("wikidata")
            ):
                hidden.append(item)

        return selected, {
            "used": True,
            "method": "llm_ranked_real_places",
            "provider": response.get("provider"),
            "model": response.get("model"),
            "reason": str(result.get("reason", ""))[:500],
            "hidden_candidates": hidden,
            "note": (
                "AI selected from real places retrieved from OpenStreetMap. "
                "Lesser-known candidates are not guaranteed to be hidden "
                "or uncrowded."
            ),
        }

    except Exception:
        # A bad AI response must not break the whole trip planner.
        return fallback, {
            "used": False,
            "method": "interest_and_distance_ranking",
            "note": (
                "AI place ranking failed; the planner used its "
                "fallback ranking."
            ),
        }


def _order(stops):
    """Arrange consecutive stops so they are reasonably close together."""

    if len(stops) < 3:
        return stops

    left = list(stops)

    current = min(
        left,
        key=lambda s: s.get("distance_km", 999999)
    )

    path = [current]
    left.remove(current)

    while left:
        current = min(
            left,
            key=lambda s: haversine_km(
                path[-1]["lat"],
                path[-1]["lon"],
                s["lat"],
                s["lon"],
            ),
        )

        path.append(current)
        left.remove(current)

    return path


def _nearest(items, lat, lon, used):
    pool = [
        item for item in items
        if item["id"] not in used
    ]

    if not pool:
        return None

    return min(
        pool,
        key=lambda item: haversine_km(
            lat,
            lon,
            item["lat"],
            item["lon"]
        ),
    )


def _stay_class(h):
    try:
        stars = float(h["stars"]) if h.get("stars") else None

    except (TypeError, ValueError):
        stars = None

    if h["kind"] == "resort" or (stars and stars >= 4):
        return "Luxury"

    if h["kind"] in ("hostel", "guest_house") or (
        stars and stars <= 2
    ):
        return "Budget"

    return "Mid-range"


def _brief(item, kind):
    keys = (
        "id", "name", "kind", "lat", "lon", "osm_url",
        "website", "phone", "opening_hours", "address",
        "cuisine", "stars", "amenities",
    )

    out = {
        key: item.get(key)
        for key in keys
    }

    out["accessibility"] = item.get("accessibility")

    if kind == "stop":
        out.update({
            "fee": item.get("fee"),
            "charge": item.get("charge"),
            "wiki": item.get("wiki"),
        })

    return out


def build_budget(p, distance_km, flight_km, a):
    """Calculate a transparent estimate using data/assumptions.json."""

    tier = p["tier"]
    travellers = p["travellers"]
    days = p["days"]
    nights = max(days - 1, 0)

    rooms = math.ceil(
        travellers / a["people_per_room"]
    )

    lines = []

    mode_rate = a["transport_per_km_per_person"][p["mode"]]

    km = (
        flight_km
        if p["mode"].startswith("Flight")
        else distance_km
    )

    if km:
        lines.append({
            "key": "transport",
            "label": "Travel to the destination and back",
            "amount": round(
                km * mode_rate * travellers * 2
            ),
            "basis": (
                f"{round(km)} km x 2 (return) x {travellers} traveller(s) "
                f"x ₹{mode_rate}/km ({p['mode']}, assumption)"
            ),
        })

    else:
        lines.append({
            "key": "transport",
            "label": "Travel to the destination and back",
            "amount": None,
            "basis": "Enter your starting place to estimate this.",
        })

    local = a["local_transport_per_day_per_person"][tier]

    lines.append({
        "key": "local",
        "label": "Local transport",
        "amount": local * days * travellers,
        "basis": (
            f"₹{local} per person per day x {days} x {travellers} "
            "(assumption)"
        ),
    })

    stay = a["stay_per_room_per_night"][tier]

    lines.append({
        "key": "stay",
        "label": "Accommodation",
        "amount": stay * nights * rooms,
        "basis": (
            f"₹{stay} per room per night x {nights} night(s) "
            f"x {rooms} room(s) "
            "(assumption; actual hotel prices differ)"
        ),
    })

    food = a["food_per_person_per_day"][tier]

    lines.append({
        "key": "food",
        "label": "Food",
        "amount": food * days * travellers,
        "basis": (
            f"₹{food} per person per day x {days} x {travellers} "
            "(assumption)"
        ),
    })

    sightseeing = a["sightseeing_per_person_per_day"][tier]

    lines.append({
        "key": "sightseeing",
        "label": "Sightseeing and entry tickets",
        "amount": sightseeing * days * travellers,
        "basis": (
            f"₹{sightseeing} per person per day x {days} x {travellers} "
            "(assumption; actual fees vary)"
        ),
    })

    subtotal = sum(
        line["amount"]
        for line in lines
        if line["amount"] is not None
    )

    other = round(
        subtotal * a["other_share_of_total"]
    )

    lines.append({
        "key": "other",
        "label": "Other and unexpected expenses",
        "amount": other,
        "basis": (
            f"{round(a['other_share_of_total'] * 100)}% "
            "of the costs above (assumption)"
        ),
    })

    total = subtotal + other

    out = {
        "lines": lines,
        "total": total,
        "per_person": round(total / travellers),
        "currency": "INR",
        "complete": all(
            line["amount"] is not None
            for line in lines
        ),
        "disclaimer": (
            "Estimates from adjustable assumptions (data/assumptions.json). "
            "They are NOT quotes, fares or booking prices. "
            "Check real prices before paying."
        ),
    }

    if not out["complete"]:
        out["note"] = (
            "The total leaves out the travel cost until you enter "
            "a starting place."
        )

    if p["budget"]:
        difference = p["budget"] - total

        out["comparison"] = {
            "budget": p["budget"],
            "difference": round(difference),
            "status": "within" if difference >= 0 else "over",
            "percent_of_budget": round(
                total / p["budget"] * 100
            ),
        }

    return out


def savings(p, distance_km, flight_km, a, base_total):
    tips = []

    if p["tier"] != TIERS[0]:
        lower_tier = dict(
            p,
            tier=TIERS[TIERS.index(p["tier"]) - 1],
        )

        cheaper_total = build_budget(
            lower_tier,
            distance_km,
            flight_km,
            a
        )["total"]

        tips.append((
            base_total - cheaper_total,
            f"Choose the {lower_tier['tier']} travel style: "
            f"about ₹{round(base_total - cheaper_total):,} less.",
        ))

    if p["days"] > 1:
        shorter = dict(
            p,
            days=p["days"] - 1
        )

        cheaper_total = build_budget(
            shorter,
            distance_km,
            flight_km,
            a
        )["total"]

        tips.append((
            base_total - cheaper_total,
            f"Shorten the trip by one day: "
            f"about ₹{round(base_total - cheaper_total):,} less.",
        ))

    if (
        distance_km or flight_km
    ) and p["mode"] != MODES[2]:

        train = dict(
            p,
            mode=MODES[2]
        )

        cheaper_total = build_budget(
            train,
            distance_km,
            flight_km or distance_km,
            a
        )["total"]

        if base_total - cheaper_total > 0:
            tips.append((
                base_total - cheaper_total,
                f"Consider travelling by train instead of "
                f"{p['mode'].split(' (')[0].lower()}: "
                f"about ₹{round(base_total - cheaper_total):,} less. "
                "Check whether a train runs on your route.",
            ))

    if p["travellers"] >= 2 and p["tier"] != "Budget":
        tips.append((
            0,
            "Consider sharing rooms and comparing guest houses or homestays.",
        ))

    tips.sort(
        key=lambda item: -item[0]
    )

    return [
        tip for _, tip in tips
    ][:4]


def _make_ai_summary(p, crowd, wx, itinerary, budget):
    """Generate an explanation from the facts already present in the plan."""

    facts = {
        "destination": p["dest"]["name"],

        "dates": [
            p["start"].isoformat(),
            (
                p["start"] + timedelta(days=p["days"] - 1)
            ).isoformat(),
        ],

        "travellers": p["travellers"],
        "style": p["tier"],
        "interests": p["interests"],
        "budget_inr": p["budget"],
        "estimated_total_inr": budget["total"],

        "crowd_estimate": (
            {
                "risk": crowd["risk_level"],
                "period": crowd["period"],
            } if crowd else None
        ),

        "weather": [
            {
                key: day.get(key)
                for key in (
                    "date",
                    "summary",
                    "temp_min_c",
                    "temp_max_c",
                    "rain_mm",
                )
            }
            for day in wx["days"]
        ],

        "itinerary": [
            {
                "day": day["day"],
                "date": day["date"],
                "stops": [
                    stop["name"]
                    for stop in day["stops"]
                ],
            }
            for day in itinerary
        ],
    }

    system = (
        "You are TourismSense AI, a travel-planning assistant. "
        "Write a short personalized overview and three practical suggestions. "
        "Use ONLY the supplied JSON facts. Do not invent attractions, "
        "hotel names, prices, opening hours, transport schedules or availability. "
        "Clearly say that budget values are estimates and crowd values are "
        "AI estimates, not live counts. Mention if the requested budget is "
        "below the estimated trip cost. Keep the response under 150 words. "
        "Use plain text and '-' bullets for suggestions."
    )

    return llm.generate(
        system,
        [{
            "role": "user",
            "content": json.dumps(
                facts,
                ensure_ascii=False
            ),
        }],
        max_tokens=700,
    )["text"]


def plan(b, deps):
    p, error = validate(b)

    if error:
        raise ValueError(error)

    d = p["dest"]
    a = assumptions()

    sources = []
    warnings = []

    def src(label, url=None, at=None):
        if not any(
            source["label"] == label
            for source in sources
        ):
            sources.append({
                "label": label,
                "url": url,
                "fetched_at": at,
            })

    # -------------------------------------------------
    # Starting location and route
    # -------------------------------------------------

    route = start = None

    if p["start_lat"] is not None:
        start = {
            "lat": p["start_lat"],
            "lon": p["start_lon"],
            "label": p["start_text"] or "your selected location",
        }

    elif p["start_text"]:
        try:
            results = routing.geocode(p["start_text"])

        except UpstreamError:
            results = []

            warnings.append(
                "The place-name search is unavailable, so travel cost "
                "could not be estimated."
            )

        if results:
            start = {
                "lat": results[0]["lat"],
                "lon": results[0]["lon"],
                "label": ", ".join(filter(None, [
                    results[0].get("name"),
                    results[0].get("region"),
                ])),
            }

        elif not warnings:
            warnings.append(
                f'Could not find the starting place "{p["start_text"]}". '
                "Try a nearby city name."
            )

    flight_km = None

    if start:
        route = routing.route(
            start["lat"],
            start["lon"],
            d["lat"],
            d["lon"],
        )

        route["from"] = start

        flight_km = round(
            haversine_km(
                start["lat"],
                start["lon"],
                d["lat"],
                d["lon"],
            )
        )

        src(
            route["source"],
            None,
            route.get("fetched_at")
        )

    # -------------------------------------------------
    # Weather for the selected dates
    # -------------------------------------------------

    wx = {
        "available": False,
        "days": [],
        "note": None,
    }

    try:
        weather_data = weather.get_weather(
            d,
            days=16
        )

        by_date = {
            item["date"]: item
            for item in weather_data["daily"]
        }

        for index in range(p["days"]):
            trip_date = (
                p["start"] + timedelta(days=index)
            ).isoformat()

            if trip_date in by_date:
                wx["days"].append(
                    by_date[trip_date]
                )

        wx.update({
            "available": bool(wx["days"]),
            "source": weather_data["source"],
            "updated": weather_data["fetched_at"],

            "advisories": [
                item
                for item in weather_data["advisories"]
                if item["date"] in {
                    day["date"]
                    for day in wx["days"]
                }
            ],
        })

        if len(wx["days"]) < p["days"]:
            wx["note"] = (
                "Weather forecasts only reach about 16 days ahead. "
                "Some trip days do not have a forecast yet. "
                "Check again closer to your travel date."
            )

        src(
            "Open-Meteo (weather)",
            "https://open-meteo.com",
            weather_data["fetched_at"],
        )

    except UpstreamError:
        wx["note"] = "Weather data is currently unavailable."

    wx_by_date = {
        item["date"]: item
        for item in wx["days"]
    }

    # -------------------------------------------------
    # Retrieve real attractions, restaurants and hotels
    # Fetch all three categories concurrently.
    # -------------------------------------------------

    def fetch(category, limit):
        try:
            items, meta = places.get_places(
                d,
                category,
                None,
                limit
            )

            return category, items, meta, None

        except UpstreamError as error:
            return category, [], None, error

    requests_to_make = [
        ("attractions", 60),
        ("restaurants", 60),
        ("hotels", 60),
    ]

    with ThreadPoolExecutor(max_workers=3) as executor:
        results = list(
            executor.map(
                lambda args: fetch(args[0], args[1]),
                requests_to_make,
            )
        )

    fetched = {}

    for category, items, meta, error in results:
        fetched[category] = items

        if error:
            warnings.append(
                f"OpenStreetMap could not be reached for {category}."
            )

        elif meta:
            src(
                "OpenStreetMap contributors (Overpass API)",
                "https://www.openstreetmap.org/copyright",
                meta["fetched_at"],
            )

    attractions = fetched["attractions"]
    restaurants = fetched["restaurants"]
    hotels = fetched["hotels"]

    # -------------------------------------------------
    # AI-assisted attraction selection
    # -------------------------------------------------

    target_count = STOPS_PER_DAY * p["days"]

    selected, selection_info = _ai_rank_places(
        attractions,
        p,
        target_count,
    )

    chosen = _order(selected)

    # Attach descriptions to selected attractions.
    if chosen:
        places.add_wikipedia(chosen, 8)

        src(
            "Wikipedia (descriptions)",
            "https://en.wikipedia.org",
            None,
        )

    # -------------------------------------------------
    # Lesser-known place suggestions
    # -------------------------------------------------

    chosen_ids = {
        item.get("id")
        for item in chosen
    }

    ai_hidden = selection_info.get(
        "hidden_candidates",
        []
    )

    # Use AI-selected lesser-known candidates first.
    hidden_candidates = [
        item
        for item in ai_hidden
        if item.get("id") not in chosen_ids
    ]

    # If the AI did not return any, use real OSM attractions
    # without Wikipedia/Wikidata links as possible local finds.
    if not hidden_candidates:
        hidden_candidates = [
            item
            for item in attractions
            if item.get("id") not in chosen_ids
            and not item.get("wikipedia")
            and not item.get("wikidata")
        ]

    hidden_candidates = sorted(
        hidden_candidates,
        key=lambda item: item.get("distance_km", 999999),
    )[:8]

    hidden_spots = [
        _brief(item, "stop")
        for item in hidden_candidates
    ]

    # -------------------------------------------------
    # Build the day-wise itinerary
    # -------------------------------------------------

    itinerary = []
    used_food = set()

    for index in range(p["days"]):
        trip_date = (
            p["start"] + timedelta(days=index)
        ).isoformat()

        day_stops = chosen[
            index * STOPS_PER_DAY:
            (index + 1) * STOPS_PER_DAY
        ]

        stops = []
        previous = None

        for item in day_stops:
            stop = _brief(item, "stop")

            if previous:
                distance = round(
                    haversine_km(
                        previous["lat"],
                        previous["lon"],
                        item["lat"],
                        item["lon"],
                    ) * ROAD_FACTOR,
                    1,
                )

                stop["leg_km"] = distance

                stop["leg_min"] = round(
                    distance / LOCAL_KMH * 60
                )

            stops.append(stop)
            previous = item

        day = {
            "day": index + 1,
            "date": trip_date,
            "weather": wx_by_date.get(trip_date),
            "stops": stops,
            "lunch": None,
            "dinner": None,

            "visit_minutes": (
                len(stops) * MINUTES_AT_STOP
                + sum(
                    stop.get("leg_min", 0)
                    for stop in stops
                )
            ),
        }

        if day_stops and restaurants:
            middle = day_stops[
                len(day_stops) // 2
            ]

            last = day_stops[-1]

            lunch = _nearest(
                restaurants,
                middle["lat"],
                middle["lon"],
                used_food,
            )

            if lunch:
                used_food.add(lunch["id"])
                day["lunch"] = _brief(
                    lunch,
                    "food"
                )

            dinner = _nearest(
                restaurants,
                last["lat"],
                last["lon"],
                used_food,
            )

            if dinner:
                used_food.add(dinner["id"])
                day["dinner"] = _brief(
                    dinner,
                    "food"
                )

        itinerary.append(day)

    # -------------------------------------------------
    # Hotel recommendations
    # -------------------------------------------------

    if chosen:
        centre = (
            sum(item["lat"] for item in chosen) / len(chosen),
            sum(item["lon"] for item in chosen) / len(chosen),
        )

    else:
        centre = (
            d["lat"],
            d["lon"]
        )

    matching_hotels = [
        hotel
        for hotel in hotels
        if _stay_class(hotel) == p["tier"]
    ]

    hotel_pool = matching_hotels or hotels

    hotel_pool = sorted(
        hotel_pool,
        key=lambda hotel: haversine_km(
            centre[0],
            centre[1],
            hotel["lat"],
            hotel["lon"],
        ),
    )[:5]

    stay = {
        "options": [
            dict(
                _brief(hotel, "stay"),
                approx_class=_stay_class(hotel),
            )
            for hotel in hotel_pool
        ],

        "note": (
            "These are real accommodation records listed in OpenStreetMap. "
            "The class is an approximate classification from available map tags. "
            "Hotel prices and room availability are not supplied by this data source. "
            "Check the property's own website or a booking provider."
        ),
    }

    # -------------------------------------------------
    # Budget and savings
    # -------------------------------------------------

    budget = build_budget(
        p,
        route["distance_km"] if route else None,
        flight_km,
        a,
    )

    if (
        route
        and route["approximate"]
        and not p["mode"].startswith("Flight")
    ):
        existing_note = budget.get("note", "")

        budget["note"] = (
            existing_note + " "
            "Travel cost uses straight-line distance because the routing "
            "service was unavailable. Actual road distance is longer."
        ).strip()

    tips = savings(
        p,
        route["distance_km"] if route else None,
        flight_km,
        a,
        budget["total"],
    )

    # -------------------------------------------------
    # AI crowd estimate
    # -------------------------------------------------

    crowd = None

    try:
        if deps.get("crowd"):
            crowd = deps["crowd"](
                d["id"],
                p["start"].month,
            )

    except Exception:
        warnings.append(
            "The crowd estimate is temporarily unavailable."
        )

    # -------------------------------------------------
    # Final trip-plan response
    # -------------------------------------------------

    out = {
        "destination": {
            "id": d["id"],
            "name": d["name"],
            "state": d["state"],
            "lat": d["lat"],
            "lon": d["lon"],
        },

        "inputs": {
            "start_place": p["start_text"] or None,
            "start_date": p["start"].isoformat(),
            "days": p["days"],
            "travellers": p["travellers"],
            "tier": p["tier"],
            "mode": p["mode"],
            "interests": p["interests"],
            "budget_total": p["budget"],
        },

        "route": route,
        "weather": wx,
        "crowd": crowd,

        "crowd_note": (
            "AI-based estimated crowd risk from historical patterns, "
            "not a live count."
        ) if crowd else None,

        "itinerary": itinerary,

        "itinerary_note": (
            None if chosen else
            "Attraction data is currently unavailable, so no sightseeing list could be built."
        ),

        "timing_assumptions": (
            f"Local travel is estimated at {LOCAL_KMH} km/h over "
            f"{ROAD_FACTOR}x the straight-line distance, with about "
            f"{MINUTES_AT_STOP} minutes at each place. These are assumptions."
        ),

        "stay": stay,
        "hidden_spots": hidden_spots,

        "ai_selection": {
            key: value
            for key, value in selection_info.items()
            if key != "hidden_candidates"
        },

        "budget": budget,
        "savings": tips,
        "warnings": warnings,
        "sources": sources,

        "generated_at": datetime.now(timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        ),

        "ai_summary": None,
        "ai_summary_error": None,
    }

    # -------------------------------------------------
    # AI-generated explanation of this personalized plan
    # -------------------------------------------------

    if llm.configured():
        try:
            out["ai_summary"] = _make_ai_summary(
                p,
                crowd,
                wx,
                itinerary,
                budget,
            )

        except llm.LLMError as error:
            out["ai_summary_error"] = str(error)

    return out
