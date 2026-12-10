
"""Real places from OpenStreetMap through the Overpass API: attractions, hotels, restaurants,
hospitals, police, pharmacies and transport. Only what OpenStreetMap contributors have
recorded is shown; missing details stay missing ("Information unavailable")."""

import time
import urllib.parse

from . import cache, wiki
from .config import OVERPASS_RETRY_DELAY, OVERPASS_URLS, TTL_EMPTY, TTL_PLACES
from .destinations import haversine_km
from .http import UpstreamError, request_json


CATEGORIES = {
    "attractions": [
        '["tourism"~"^(attraction|museum|viewpoint|zoo|theme_park|gallery|aquarium)$"]["name"]',
        '["historic"~"^(fort|castle|monument|memorial|archaeological_site|ruins|palace)$"]["name"]',
        '["natural"~"^(beach|waterfall|peak|cave_entrance)$"]["name"]',
        '["leisure"~"^(park|garden|nature_reserve)$"]["name"]'
    ],

    "hotels": [
        '["tourism"~"^(hotel|guest_house|hostel|resort|motel|apartment)$"]["name"]'
    ],

    "restaurants": [
        '["amenity"~"^(restaurant|cafe|fast_food|food_court)$"]["name"]'
    ],

    "hospitals": [
        '["amenity"~"^(hospital|clinic)$"]'
    ],

    "police": [
        '["amenity"="police"]'
    ],

    "pharmacies": [
        '["amenity"="pharmacy"]'
    ],

    "transport": [
        '["railway"="station"]["name"]',
        '["amenity"="bus_station"]["name"]',
        '["aeroway"="aerodrome"]["name"]'
    ],
}


INTEREST_TAGS = {
    "nature": {
        "beach", "waterfall", "peak", "park", "garden",
        "nature_reserve", "viewpoint", "cave_entrance"
    },

    "adventure": {
        "waterfall", "peak", "theme_park",
        "cave_entrance", "viewpoint", "beach"
    },

    "heritage": {
        "fort", "castle", "monument", "memorial",
        "archaeological_site", "ruins", "palace",
        "museum", "gallery"
    },

    "relaxation": {
        "beach", "park", "garden",
        "nature_reserve", "viewpoint"
    },

    "food": set(),
}


def _query(dest, category, radius, limit):
    parts = "".join(
        f"nwr{sel}(around:{radius},{dest['lat']},{dest['lon']});"
        for sel in CATEGORIES[category]
    )

    return f"[out:json][timeout:25];({parts});out center {limit};"


def _busy(res):
    """Detect Overpass queries that timed out despite returning HTTP 200."""

    remark = str(res.get("remark", "")).lower() if isinstance(res, dict) else ""

    return any(
        word in remark
        for word in (
            "runtime error",
            "timed out",
            "out of memory",
            "too many"
        )
    )


def _overpass(query):
    """Try configured Overpass servers and retry if they are temporarily busy."""

    last = None

    for attempt in range(2):

        for url in OVERPASS_URLS:

            try:
                res = request_json(
                    url,
                    data="data=" + urllib.parse.quote(query),
                    timeout=40
                )

            except UpstreamError as e:
                last = e
                continue

            if _busy(res):
                last = UpstreamError(
                    "OpenStreetMap's free public server was too busy and timed out. "
                    "Please try again in a minute.",
                    504
                )
                continue

            return res

        if (
            attempt == 0
            and OVERPASS_RETRY_DELAY > 0
            and last is not None
            and last.status in (None, 429, 502, 503, 504)
        ):
            time.sleep(OVERPASS_RETRY_DELAY)

        else:
            break

    raise last or UpstreamError("No Overpass server configured")


def _amenities(t):
    out = []

    if (
        t.get("internet_access") in ("wlan", "wifi", "yes")
        or t.get("wifi") == "yes"
    ):
        out.append("Wi-Fi")

    if t.get("air_conditioning") == "yes":
        out.append("Air conditioning")

    if (
        t.get("swimming_pool") == "yes"
        or t.get("leisure") == "swimming_pool"
    ):
        out.append("Swimming pool")

    if t.get("breakfast") == "yes":
        out.append("Breakfast")

    return out


def _normalize(el, dest, category):
    t = el.get("tags") or {}

    lat = el.get("lat", (el.get("center") or {}).get("lat"))
    lon = el.get("lon", (el.get("center") or {}).get("lon"))

    if lat is None or lon is None:
        return None

    # Use the English name when available, otherwise use the normal name.
    name = t.get("name:en") or t.get("name")

    # Do not display unnamed records in the results.
    if not name or not str(name).strip():
        return None

    kind = next(
        (
            t[k]
            for k in (
                "tourism",
                "historic",
                "natural",
                "leisure",
                "amenity",
                "railway",
                "aeroway"
            )
            if t.get(k)
        ),
        None
    )

    street = " ".join(
        filter(
            None,
            [
                t.get("addr:housenumber"),
                t.get("addr:street")
            ]
        )
    )

    address = ", ".join(
        filter(
            None,
            [
                street,
                t.get("addr:suburb"),
                t.get("addr:city"),
                t.get("addr:postcode")
            ]
        )
    ) or None

    return {
        "id": f"{el['type']}/{el['id']}",

        "osm_url": (
            f"https://www.openstreetmap.org/"
            f"{el['type']}/{el['id']}"
        ),

        "name": name,
        "kind": kind,
        "category": category,

        "lat": lat,
        "lon": lon,

        "distance_km": round(
            haversine_km(
                dest["lat"],
                dest["lon"],
                lat,
                lon
            ),
            1
        ),

        "website": (
            t.get("website")
            or t.get("contact:website")
        ),

        "phone": (
            t.get("phone")
            or t.get("contact:phone")
        ),

        "email": (
            t.get("email")
            or t.get("contact:email")
        ),

        "opening_hours": t.get("opening_hours"),
        "fee": t.get("fee"),
        "charge": t.get("charge"),
        "stars": t.get("stars"),
        "cuisine": t.get("cuisine"),

        "wikipedia": t.get("wikipedia"),
        "wikidata": t.get("wikidata"),

        "address": address,

        "amenities": _amenities(t),

        "accessibility": {
            "wheelchair": t.get("wheelchair"),
            "toilets_wheelchair": t.get("toilets:wheelchair"),
            "wheelchair_note": t.get("wheelchair:description"),
            "parking": t.get("parking")
        },
    }


def _rank(items, category):

    if category == "attractions":

        def score(i):
            return -(
                2 * bool(i["wikipedia"] or i["wikidata"])
                + bool(i["website"])
                + bool(i["opening_hours"])
            )

        return sorted(
            items,
            key=lambda i: (
                score(i),
                i["distance_km"]
            )
        )

    return sorted(
        items,
        key=lambda i: i["distance_km"]
    )


def get_places(
    dest,
    category,
    radius=None,
    limit=40,
    refresh=False
):
    """Return nearby places and metadata.

    Raises UpstreamError if OpenStreetMap cannot be reached
    and no cached results are available.
    """

    if category not in CATEGORIES:
        raise ValueError("unknown category")

    radius = int(
        radius or dest.get("radius_m", 10000)
    )

    def fetch():

        raw = _overpass(
            _query(
                dest,
                category,
                radius,
                150
            )
        )

        seen = set()
        items = []

        for el in raw.get("elements", []):

            it = _normalize(
                el,
                dest,
                category
            )

            if not it:
                continue

            key = (it["name"] or it["id"]).lower()

            if key in seen:
                continue

            seen.add(key)
            items.append(it)

        return items

    # v2 forces fresh results instead of reusing old cached records.
    key = (
        f"places:v2:{dest['id']}:"
        f"{category}:{radius}"
    )

    if refresh:
        cache.delete(key)

    items, meta = cache.cached(
        key,
        TTL_PLACES,
        fetch,
        empty_ttl=TTL_EMPTY
    )

    meta["source"] = (
        "OpenStreetMap contributors via Overpass API "
        "(community data; may be incomplete or outdated)"
    )

    return _rank(items, category)[:limit], meta


def add_wikipedia(items, max_items=6):
    """Attach Wikipedia text and images to linked attractions."""

    done = 0

    for it in items:

        if done >= max_items:
            break

        w = it.get("wikipedia") or ""

        if ":" in w and w.split(":", 1)[0] == "en":

            info = wiki.summary(
                w.split(":", 1)[1]
            )

            if info:

                it["wiki"] = {
                    k: info[k]
                    for k in (
                        "text",
                        "image",
                        "page_url",
                        "source",
                        "license"
                    )
                }

                done += 1

    return items
