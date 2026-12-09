"""Emergency numbers (official, with the page that lists them) and travel alerts.
Only weather advisories can be derived automatically. Road closures, restrictions and public
advisories have no reliable free live source, so they are reported as unavailable with
official links instead of being invented."""
import json

from .config import DATA_DIR

_emergency = None


def emergency():
    global _emergency
    if _emergency is None:
        _emergency = json.loads((DATA_DIR / "emergency.json").read_text(encoding="utf-8"))
    return _emergency


def alerts(dest, weather):
    return {
        "destination": dest["id"],
        "weather_advisories": weather["advisories"] if weather else [],
        "weather_source": weather["source"] if weather else None,
        "weather_updated": weather["fetched_at"] if weather else None,
        "weather_note": weather["advisory_note"] if weather else "Weather data is currently unavailable.",
        "weather_available": weather is not None,
        "unavailable": [
            {"topic": "Road closures", "message": "Information unavailable: no reliable live source is connected. Check NHAI and the state police or PWD pages."},
            {"topic": "Destination restrictions and permits", "message": "Information unavailable. Check the official tourism department of the state before you travel."},
            {"topic": "Public travel advisories", "message": "Information unavailable. Official advisories are published by the Ministry of Tourism and state governments."},
        ],
        "official_links": emergency()["official_links"],
    }
