"""Place-name lookup (Open-Meteo geocoding) and driving routes (OSRM). If routing is down the
caller gets a clearly labelled straight-line distance instead of an invented road distance."""
from . import cache
from .config import GEOCODING_URL, OSRM_URL, TTL_GEOCODE, TTL_ROUTE
from .destinations import haversine_km
from .http import UpstreamError, request_json


def geocode(query, count=5):
    q = (query or "").strip()
    if len(q) < 2:
        return []

    limit = max(1, min(int(count or 5), 20))

    def fetch():
        res = request_json(
            f"{GEOCODING_URL}/v1/search",
            {
                "name": q,
                "count": limit,
                "language": "en",
                "format": "json",
                "countryCode": "IN",
            },
        )
        if not res or not res.get("results"):
            res = request_json(
                f"{GEOCODING_URL}/v1/search",
                {
                    "name": q,
                    "count": limit,
                    "language": "en",
                    "format": "json",
                },
            )
        return res or {}

    try:
        raw, _ = cache.cached(f"geo:{limit}:{q.lower()}", TTL_GEOCODE, fetch)
    except UpstreamError:
        return []

    results = raw.get("results") if isinstance(raw, dict) else None
    if not isinstance(results, list):
        return []

    places = []
    for r in results:
        lat = r.get("latitude")
        lon = r.get("longitude")
        if lat is None or lon is None:
            continue
        places.append(
            {
                "name": r.get("name"),
                "region": r.get("admin1"),
                "country_code": r.get("country_code"),
                "lat": float(lat),
                "lon": float(lon),
            }
        )
    return places


def route(lat1, lon1, lat2, lon2):
    """Driving route. Returns dict with distance_km, duration_min, geometry (GeoJSON line) and
    `approximate` True when only a straight-line estimate was possible."""
    lat1, lon1, lat2, lon2 = float(lat1), float(lon1), float(lat2), float(lon2)
    key = f"route:{lat1:.3f},{lon1:.3f}>{lat2:.3f},{lon2:.3f}"

    def fetch():
        res = request_json(
            f"{OSRM_URL}/route/v1/driving/{lon1},{lat1};{lon2},{lat2}",
            {"overview": "simplified", "geometries": "geojson"},
        )
        if not isinstance(res, dict) or res.get("code") != "Ok" or not res.get("routes"):
            raise UpstreamError("Routing service found no driving route")
        return res

    try:
        raw, meta = cache.cached(key, TTL_ROUTE, fetch)
        r = raw["routes"][0]
        fetched_at = meta.get("fetched_at") if isinstance(meta, dict) else None
        return {
            "distance_km": round(r["distance"] / 1000, 1),
            "duration_min": round(r["duration"] / 60),
            "geometry": r.get("geometry"),
            "approximate": False,
            "source": "OSRM routing on OpenStreetMap data (driving)",
            "fetched_at": fetched_at,
        }
    except UpstreamError as e:
        km = round(haversine_km(lat1, lon1, lat2, lon2), 1)
        return {
            "distance_km": km,
            "duration_min": None,
            "geometry": None,
            "approximate": True,
            "source": "Straight-line distance (routing service unavailable; real road distance is longer)",
            "error": str(e),
        }