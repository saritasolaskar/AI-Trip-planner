"""Live weather from Open-Meteo (free, no key). Includes the time of the latest update."""
from . import cache
from .config import OPEN_METEO_URL, TTL_WEATHER
from .http import request_json

WMO = {0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast", 45: "Fog", 48: "Rime fog",
       51: "Light drizzle", 53: "Drizzle", 55: "Heavy drizzle", 56: "Freezing drizzle", 57: "Heavy freezing drizzle",
       61: "Light rain", 63: "Rain", 65: "Heavy rain", 66: "Freezing rain", 67: "Heavy freezing rain",
       71: "Light snow", 73: "Snow", 75: "Heavy snow", 77: "Snow grains", 80: "Light rain showers",
       81: "Rain showers", 82: "Violent rain showers", 85: "Snow showers", 86: "Heavy snow showers",
       95: "Thunderstorm", 96: "Thunderstorm with hail", 99: "Thunderstorm with heavy hail"}

CURRENT = "temperature_2m,relative_humidity_2m,apparent_temperature,precipitation,weather_code,wind_speed_10m,wind_gusts_10m"
DAILY = ("weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,"
         "precipitation_probability_max,wind_speed_10m_max,wind_gusts_10m_max")


def _fetch(lat, lon, days):
    return request_json(f"{OPEN_METEO_URL}/v1/forecast", {
        "latitude": lat, "longitude": lon, "current": CURRENT, "daily": DAILY,
        "timezone": "Asia/Kolkata", "forecast_days": days})


def _advisories(daily):
    """Automatic notes from forecast numbers. NOT official warnings (IMD issues those)."""
    out = []
    for d in daily:
        if (d["rain_mm"] or 0) >= 64.5:
            out.append({"date": d["date"], "type": "heavy_rain", "severity": "high" if d["rain_mm"] >= 115.6 else "medium",
                        "text": f"Heavy rain forecast ({d['rain_mm']:.0f} mm in the day)."})
        if (d["temp_max_c"] or 0) >= 40:
            out.append({"date": d["date"], "type": "heat", "severity": "medium",
                        "text": f"Very hot day forecast ({d['temp_max_c']:.0f} °C). Drink water and avoid midday sun."})
        if (d["gust_max_kmh"] or 0) >= 60:
            out.append({"date": d["date"], "type": "wind", "severity": "medium",
                        "text": f"Strong wind gusts forecast ({d['gust_max_kmh']:.0f} km/h)."})
        if d["code"] in (95, 96, 99):
            out.append({"date": d["date"], "type": "thunderstorm", "severity": "medium", "text": "Thunderstorm forecast."})
        if d["temp_min_c"] is not None and d["temp_min_c"] <= 2:
            out.append({"date": d["date"], "type": "cold", "severity": "medium",
                        "text": f"Near-freezing night forecast ({d['temp_min_c']:.0f} °C)."})
    return out


def normalize(raw, meta):
    cur = raw.get("current") or {}
    d = raw.get("daily") or {}
    daily = []
    for i, date in enumerate(d.get("time", [])):
        def col(name):
            v = d.get(name) or []
            return v[i] if i < len(v) else None
        daily.append({"date": date, "code": col("weather_code"), "summary": WMO.get(col("weather_code")),
                      "temp_max_c": col("temperature_2m_max"), "temp_min_c": col("temperature_2m_min"),
                      "rain_mm": col("precipitation_sum"), "rain_chance_pct": col("precipitation_probability_max"),
                      "wind_max_kmh": col("wind_speed_10m_max"), "gust_max_kmh": col("wind_gusts_10m_max")})
    return {
        "source": "Open-Meteo (open-meteo.com)",
        "timezone": raw.get("timezone"),
        "observed_at": cur.get("time"),          # local time of the latest reading
        "fetched_at": meta["fetched_at"],        # when this server last asked Open-Meteo (UTC)
        "stale": meta["stale"],
        "current": {"temperature_c": cur.get("temperature_2m"), "feels_like_c": cur.get("apparent_temperature"),
                    "humidity_pct": cur.get("relative_humidity_2m"), "rain_mm": cur.get("precipitation"),
                    "wind_kmh": cur.get("wind_speed_10m"), "gust_kmh": cur.get("wind_gusts_10m"),
                    "code": cur.get("weather_code"), "summary": WMO.get(cur.get("weather_code"))},
        "daily": daily,
        "advisories": _advisories(daily),
        "advisory_note": "Automatic notes from forecast numbers, not official warnings. Official warnings: mausam.imd.gov.in",
    }


def get_weather(dest, days=7):
    raw, meta = cache.cached(f"weather:{dest['id']}:{days}", TTL_WEATHER, lambda: _fetch(dest["lat"], dest["lon"], days))
    return normalize(raw, meta)
