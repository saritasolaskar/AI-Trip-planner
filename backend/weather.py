
"""Weather services from Open-Meteo.

Existing live weather is retained.
Historical monthly weather is added for Travel Insights.
"""

from collections import Counter
from datetime import date

from . import cache
from .config import OPEN_METEO_URL, TTL_WEATHER
from .http import request_json


WMO = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Rime fog",
    51: "Light drizzle",
    53: "Drizzle",
    55: "Heavy drizzle",
    56: "Freezing drizzle",
    57: "Heavy freezing drizzle",
    61: "Light rain",
    63: "Rain",
    65: "Heavy rain",
    66: "Freezing rain",
    67: "Heavy freezing rain",
    71: "Light snow",
    73: "Snow",
    75: "Heavy snow",
    77: "Snow grains",
    80: "Light rain showers",
    81: "Rain showers",
    82: "Violent rain showers",
    85: "Snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm with hail",
    99: "Thunderstorm with heavy hail"
}

CURRENT = (
    "temperature_2m,relative_humidity_2m,apparent_temperature,"
    "precipitation,weather_code,wind_speed_10m,wind_gusts_10m"
)

DAILY = (
    "weather_code,temperature_2m_max,temperature_2m_min,"
    "precipitation_sum,precipitation_probability_max,"
    "wind_speed_10m_max,wind_gusts_10m_max"
)

MONTHLY_DAILY = (
    "weather_code,temperature_2m_max,temperature_2m_min,"
    "precipitation_sum"
)


# --------------------------------------------------
# EXISTING LIVE WEATHER FUNCTIONS
# --------------------------------------------------

def _fetch(lat, lon, days):
    return request_json(
        f"{OPEN_METEO_URL}/v1/forecast",
        {
            "latitude": lat,
            "longitude": lon,
            "current": CURRENT,
            "daily": DAILY,
            "timezone": "Asia/Kolkata",
            "forecast_days": days
        }
    )


def _advisories(daily):
    """Automatic notes from forecast numbers. NOT official warnings."""
    out = []

    for d in daily:

        if (d["rain_mm"] or 0) >= 64.5:
            out.append({
                "date": d["date"],
                "type": "heavy_rain",
                "severity": (
                    "high" if d["rain_mm"] >= 115.6 else "medium"
                ),
                "text": (
                    f"Heavy rain forecast "
                    f"({d['rain_mm']:.0f} mm in the day)."
                )
            })

        if (d["temp_max_c"] or 0) >= 40:
            out.append({
                "date": d["date"],
                "type": "heat",
                "severity": "medium",
                "text": (
                    f"Very hot day forecast "
                    f"({d['temp_max_c']:.0f} °C). "
                    "Drink water and avoid midday sun."
                )
            })

        if (d["gust_max_kmh"] or 0) >= 60:
            out.append({
                "date": d["date"],
                "type": "wind",
                "severity": "medium",
                "text": (
                    f"Strong wind gusts forecast "
                    f"({d['gust_max_kmh']:.0f} km/h)."
                )
            })

        if d["code"] in (95, 96, 99):
            out.append({
                "date": d["date"],
                "type": "thunderstorm",
                "severity": "medium",
                "text": "Thunderstorm forecast."
            })

        if (
            d["temp_min_c"] is not None
            and d["temp_min_c"] <= 2
        ):
            out.append({
                "date": d["date"],
                "type": "cold",
                "severity": "medium",
                "text": (
                    f"Near-freezing night forecast "
                    f"({d['temp_min_c']:.0f} °C)."
                )
            })

    return out


def normalize(raw, meta):
    cur = raw.get("current") or {}
    d = raw.get("daily") or {}
    daily = []

    for i, date_value in enumerate(d.get("time", [])):

        def col(name):
            values = d.get(name) or []
            return values[i] if i < len(values) else None

        daily.append({
            "date": date_value,
            "code": col("weather_code"),
            "summary": WMO.get(col("weather_code")),
            "temp_max_c": col("temperature_2m_max"),
            "temp_min_c": col("temperature_2m_min"),
            "rain_mm": col("precipitation_sum"),
            "rain_chance_pct": col("precipitation_probability_max"),
            "wind_max_kmh": col("wind_speed_10m_max"),
            "gust_max_kmh": col("wind_gusts_10m_max")
        })

    return {
        "source": "Open-Meteo (open-meteo.com)",
        "timezone": raw.get("timezone"),
        "observed_at": cur.get("time"),
        "fetched_at": meta["fetched_at"],
        "stale": meta["stale"],

        "current": {
            "temperature_c": cur.get("temperature_2m"),
            "feels_like_c": cur.get("apparent_temperature"),
            "humidity_pct": cur.get("relative_humidity_2m"),
            "rain_mm": cur.get("precipitation"),
            "wind_kmh": cur.get("wind_speed_10m"),
            "gust_kmh": cur.get("wind_gusts_10m"),
            "code": cur.get("weather_code"),
            "summary": WMO.get(cur.get("weather_code"))
        },

        "daily": daily,
        "advisories": _advisories(daily),

        "advisory_note": (
            "Automatic notes from forecast numbers, not official warnings. "
            "Official warnings: mausam.imd.gov.in"
        )
    }


def get_weather(dest, days=7):
    """Existing live weather function. Kept compatible."""

    raw, meta = cache.cached(
        f"weather:{dest['id']}:{days}",
        TTL_WEATHER,
        lambda: _fetch(dest["lat"], dest["lon"], days)
    )

    return normalize(raw, meta)


# --------------------------------------------------
# NEW HISTORICAL MONTHLY WEATHER
# Used by the Insights page only.
# --------------------------------------------------

def _fetch_monthly_history(lat, lon):
    """Fetch five completed years of historical daily weather."""

    current_year = date.today().year
    end_year = current_year - 1
    start_year = end_year - 4

    return request_json(
        "https://archive-api.open-meteo.com/v1/archive",
        {
            "latitude": lat,
            "longitude": lon,
            "start_date": f"{start_year}-01-01",
            "end_date": f"{end_year}-12-31",
            "daily": MONTHLY_DAILY,
            "timezone": "Asia/Kolkata"
        }
    )


def get_monthly_climate(dest, month):
    """Calculate historical average weather for a selected month."""

    month = int(month)

    if month < 1 or month > 12:
        raise ValueError("Month must be between 1 and 12.")

    current_year = date.today().year
    end_year = current_year - 1
    start_year = end_year - 4

    raw, meta = cache.cached(
        f"monthly-weather:{dest['id']}:{start_year}:{end_year}",
        30 * 24 * 60 * 60,
        lambda: _fetch_monthly_history(
            dest["lat"],
            dest["lon"]
        )
    )

    daily = raw.get("daily") or {}
    dates = daily.get("time") or []

    maximums = []
    minimums = []
    rainfall = []
    weather_codes = []

    rainy_days = 0
    matching_days = 0

    for index, date_value in enumerate(dates):

        try:
            day_date = date.fromisoformat(date_value)
        except (TypeError, ValueError):
            continue

        if day_date.month != month:
            continue

        matching_days += 1

        def value(name):
            values = daily.get(name) or []
            return values[index] if index < len(values) else None

        maximum = value("temperature_2m_max")
        minimum = value("temperature_2m_min")
        rain = value("precipitation_sum")
        code = value("weather_code")

        if maximum is not None:
            maximums.append(float(maximum))

        if minimum is not None:
            minimums.append(float(minimum))

        if rain is not None:
            rainfall.append(float(rain))

            if float(rain) >= 1:
                rainy_days += 1

        if code is not None:
            weather_codes.append(int(code))

    if not maximums or not minimums:
        raise ValueError(
            "Historical weather information is not available."
        )

    def average(values):
        if not values:
            return None

        return round(sum(values) / len(values), 1)

    common_code = (
        Counter(weather_codes).most_common(1)[0][0]
        if weather_codes else None
    )

    return {
        "destination": dest["id"],
        "destination_name": dest["name"],
        "month": month,
        "years_used": f"{start_year}-{end_year}",
        "days_analysed": matching_days,

        "average_max_temp_c": average(maximums),
        "average_min_temp_c": average(minimums),
        "average_rainfall_mm": average(rainfall),

        "rainy_days": rainy_days,
        "common_weather": WMO.get(
            common_code,
            "Variable conditions"
        ),

        "source": "Open-Meteo Historical Weather Archive",
        "fetched_at": meta["fetched_at"],
        "stale": meta["stale"],

        "note": (
            "These values are historical averages for the selected "
            "month. They are not a live forecast or a guarantee "
            "of future weather."
        )
    }
