
"""Public data routes: destinations, weather, places, geocoding, routes, alerts, emergency, live crowd."""
import hmac
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from flask import Blueprint, jsonify, request

from . import config as C, db, places, routing, safety, weather, wiki
from . import destinations as DEST
from .http import UpstreamError

bp = Blueprint("data", __name__)


def _err(message, code=400, **extra):
    return jsonify({"error": message, **extra}), code


def _dest_or_404():
    d = DEST.get(request.args.get("destination", ""))
    return d, (None if d else _err(
        "Unknown destination.",
        404,
        valid=[x["id"] for x in DEST.all_destinations()]
    ))


def dest_view(d, with_wiki=True):
    out = {
        k: d[k]
        for k in (
            "id", "name", "state", "lat", "lon",
            "categories", "radius_m"
        )
    }

    w = wiki.summary(d["wiki_title"]) if with_wiki else None

    out["description"] = w["text"] if w else None
    out["description_source"] = (
        {
            "name": "Wikipedia",
            "url": w["page_url"],
            "license": w["license"]
        } if w else None
    )
    out["image"] = (
        {
            "url": w["image"],
            "credit": "Wikipedia / Wikimedia Commons",
            "page": w["page_url"]
        } if w and w["image"] else None
    )
    out["info_available"] = bool(w)

    return out


@bp.get("/api/destinations")
def destinations():
    with ThreadPoolExecutor(max_workers=8) as ex:
        items = list(ex.map(dest_view, DEST.all_destinations()))

    return jsonify({
        "destinations": items,
        "note": (
            "Descriptions and images are loaded from Wikipedia; "
            "'Information unavailable' is shown when they cannot be loaded."
        )
    })


@bp.get("/api/destinations/<dest_id>")
def destination(dest_id):
    d = DEST.get(dest_id)
    return jsonify(dest_view(d)) if d else _err("Unknown destination.", 404)



@bp.get("/api/weather")
def weather_route():
    d, bad = _dest_or_404()
    if bad:
        return bad

    selected_month = request.args.get("month")

    try:
        # If a month is selected, return historical monthly weather
        if selected_month:
            try:
                month = int(selected_month)

                if month < 1 or month > 12:
                    return _err("Month must be between 1 and 12.", 400)

            except ValueError:
                return _err("Invalid month.", 400)

            return jsonify(weather.get_monthly_climate(d, month))

        # If no month is selected, keep the existing live 7-day forecast
        return jsonify(weather.get_weather(d))

    except UpstreamError as e:
        return _err(
            "Weather data is currently unavailable.",
            502,
            unavailable=True,
            detail=str(e)
        )
    # Existing live-weather behaviour.
    # Other pages that call /api/weather without a month
    # will continue receiving the normal live forecast.

    try:
        return jsonify(weather.get_weather(d))

    except UpstreamError as e:
        return _err(
            "Weather data is currently unavailable.",
            502,
            unavailable=True,
            detail=str(e)
        )


@bp.get("/api/places")
def places_route():
    d, bad = _dest_or_404()
    if bad:
        return bad

    cat = request.args.get("category", "attractions")

    if cat not in places.CATEGORIES:
        return _err("Unknown category.", 400, valid=list(places.CATEGORIES))

    try:
        limit = max(1, min(100, int(request.args.get("limit", 30))))
        radius = request.args.get("radius")
        radius = max(500, min(30000, int(radius))) if radius else None
    except ValueError:
        return _err("limit and radius must be numbers.")

    try:
        items, meta = places.get_places(
            d,
            cat,
            radius,
            limit,
            refresh=request.args.get("refresh") == "1"
        )
    except UpstreamError as e:
        return _err(
            "Place data is currently unavailable.",
            502,
            unavailable=True,
            detail=str(e)
        )

    if cat == "attractions" and request.args.get("wiki", "1") == "1":
        places.add_wikipedia(items)

    return jsonify({
        "destination": d["id"],
        "category": cat,
        "count": len(items),
        "items": items,
        "source": meta["source"],
        "fetched_at": meta["fetched_at"],
        "stale": meta["stale"]
    })


@bp.get("/api/geocode")
def geocode_route():
    try:
        return jsonify({
            "results": routing.geocode(request.args.get("q", ""))
        })
    except UpstreamError as e:
        return _err(
            "Place search is currently unavailable.",
            502,
            unavailable=True,
            detail=str(e)
        )


@bp.get("/api/route")
def route_route():
    d, bad = _dest_or_404()
    if bad:
        return bad

    try:
        lat = float(request.args["from_lat"])
        lon = float(request.args["from_lon"])
    except (KeyError, ValueError):
        q = request.args.get("from_q", "")

        try:
            g = routing.geocode(q)
        except UpstreamError as e:
            return _err(
                "Place search is currently unavailable.",
                502,
                unavailable=True,
                detail=str(e)
            )

        if not g:
            return _err("Could not find that starting place.", 404)

        lat, lon = g[0]["lat"], g[0]["lon"]

    return jsonify({
        "from": {"lat": lat, "lon": lon},
        "to": {
            "lat": d["lat"],
            "lon": d["lon"],
            "name": d["name"]
        },
        **routing.route(lat, lon, d["lat"], d["lon"])
    })


@bp.get("/api/alerts")
def alerts_route():
    d, bad = _dest_or_404()
    if bad:
        return bad

    try:
        w = weather.get_weather(d)
    except UpstreamError:
        w = None

    return jsonify(safety.alerts(d, w))


# -------------------------------------------------
# EMERGENCY NUMBERS
# Return emergency numbers immediately.
# Nearby services are loaded through a separate endpoint.
# -------------------------------------------------

@bp.get("/api/emergency")
def emergency_route():
    data = dict(safety.emergency())
    data["nearby"] = None
    return jsonify(data)


def _fetch_nearby_category(d, cat):
    """Fetch one nearby-services category safely."""
    try:
        items, meta = places.get_places(d, cat, limit=8)

        return cat, {
            "items": items,
            "source": meta["source"],
            "fetched_at": meta["fetched_at"]
        }

    except UpstreamError:
        return cat, {
            "items": [],
            "unavailable": True,
            "source": "OpenStreetMap (currently unreachable)"
        }


@bp.get("/api/emergency/nearby")
def emergency_nearby_route():
    d, bad = _dest_or_404()
    if bad:
        return bad

    categories = ("hospitals", "police", "pharmacies")

    # Fetch all three categories simultaneously.
    with ThreadPoolExecutor(max_workers=3) as executor:
        results = executor.map(
            lambda cat: _fetch_nearby_category(d, cat),
            categories
        )

    nearby = dict(results)

    return jsonify({
        "destination": d["id"],
        "nearby": nearby
    })


# ---------- live crowd (readings from a real sensor / provider) ----------

def _place_key(raw):
    raw = (raw or "").strip()

    if DEST.get(raw):
        return f"dest:{raw}"

    if re.fullmatch(r"dest:[a-z0-9_-]+", raw) and DEST.get(raw[5:]):
        return raw

    if re.fullmatch(r"osm:(node|way|relation)/\d+", raw):
        return raw

    return None


@bp.post("/api/live-crowd")
def live_crowd_post():
    """Sensors or a crowd-data provider POST real readings here (header X-API-Token)."""

    if not C.LIVE_CROWD_TOKEN:
        return _err(
            "Live crowd ingestion is disabled. "
            "Set LIVE_CROWD_TOKEN in .env to enable it.",
            503
        )

    if not hmac.compare_digest(
        request.headers.get("X-API-Token", ""),
        C.LIVE_CROWD_TOKEN
    ):
        return _err("Invalid or missing X-API-Token.", 401)

    body = request.get_json(silent=True) or {}

    key = _place_key(body.get("place") or body.get("destination"))
    level = body.get("level")
    source = str(body.get("source", "")).strip()[:80]
    count = body.get("count")

    if not key:
        return _err(
            "place must be a destination id or an OpenStreetMap id "
            "like osm:node/123."
        )

    if level not in ("Low", "Medium", "High"):
        return _err("level must be Low, Medium or High.")

    if not source:
        return _err("source is required (name of the sensor or provider).")

    if count is not None and (
        not isinstance(count, int)
        or isinstance(count, bool)
        or count < 0
    ):
        return _err("count must be a non-negative integer.")

    measured = body.get("measured_at") or db.now_iso()

    try:
        datetime.strptime(measured, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return _err(
            "measured_at must look like "
            "2026-11-03T10:15:00Z (UTC)."
        )

    rid = db.add_live_crowd(
        key,
        level,
        count,
        source,
        measured
    )

    return jsonify({"ok": True, "id": rid}), 201


@bp.get("/api/live-crowd")
def live_crowd_get():
    key = _place_key(
        request.args.get("destination")
        or request.args.get("place")
    )

    if not key:
        return _err("Unknown place.", 404)

    live = db.latest_live_crowd(
        key,
        C.LIVE_CROWD_MAX_AGE_MIN
    )

    return jsonify({
        "place": key,
        "live_available": live is not None,
        "live": live,
        "message": (
            None if live
            else "Live crowd data is currently unavailable."
        )
    })
