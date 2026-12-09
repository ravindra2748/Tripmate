import calendar
import re
import time
from datetime import date, timedelta
from typing import Any

import httpx
from langchain_core.tools import tool
from tripmate.config import settings
from tripmate.logger import get_logger, log_event

logger = get_logger("tripmate.tools.weather", settings.log_level)

GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"

WMO_WEATHER_CODES: dict[int, str] = {
    0: "clear sky",
    1: "mainly clear",
    2: "partly cloudy",
    3: "overcast",
    45: "foggy",
    48: "depositing rime fog",
    51: "light drizzle",
    53: "moderate drizzle",
    55: "dense drizzle",
    61: "slight rain",
    63: "moderate rain",
    65: "heavy rain",
    71: "slight snow",
    73: "moderate snow",
    75: "heavy snow",
    80: "rain showers",
    81: "moderate rain showers",
    82: "violent rain showers",
    85: "snow showers",
    95: "thunderstorm",
}

MONTH_MAP = {name.lower(): idx for idx, name in enumerate(calendar.month_name) if name}
MONTH_MAP.update({abbr.lower(): idx for idx, abbr in enumerate(calendar.month_abbr) if abbr})


def _geocode_city(client: httpx.Client, city: str) -> dict[str, Any] | None:
    resp = client.get(GEOCODE_URL, params={"name": city, "count": 1, "language": "en", "format": "json"})
    resp.raise_for_status()
    results = resp.json().get("results")
    return results[0] if results else None


def _parse_date_or_month(date_or_month: str) -> tuple[str, date, date]:
    """Return (mode, start_date, end_date) where mode is 'forecast' or 'historical_typical'."""
    text = date_or_month.strip().lower()
    today = date.today()

    if text in {"today", "now"}:
        return "forecast", today, today
    if text == "tomorrow":
        d = today + timedelta(days=1)
        return "forecast", d, d

    # Exact ISO date: YYYY-MM-DD
    iso_match = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", text)
    if iso_match:
        target = date.fromisoformat(iso_match.group(1))
        days_ahead = (target - today).days
        if 0 <= days_ahead <= 15:
            return "forecast", target, target
        # Use same date from last year for seasonal estimate
        ref_year = today.year - 1 if target > today else target.year
        safe_day = min(target.day, calendar.monthrange(ref_year, target.month)[1])
        ref_date = date(ref_year, target.month, safe_day)
        return "historical_typical", ref_date, ref_date

    # Month name (e.g., "November", "mid-July", "Dec")
    for token in re.findall(r"[a-z]+", text):
        if token in MONTH_MAP:
            month_num = MONTH_MAP[token]
            ref_year = today.year - 1 if month_num >= today.month else today.year
            last_day = calendar.monthrange(ref_year, month_num)[1]
            return "historical_typical", date(ref_year, month_num, 1), date(ref_year, month_num, last_day)

    raise ValueError(
        f"Could not parse date_or_month='{date_or_month}'. "
        "Use a month name (e.g., 'November') or YYYY-MM-DD date."
    )


def _summarize_conditions(codes: list[int | None]) -> str:
    valid = [c for c in codes if c is not None]
    if not valid:
        return "conditions unavailable"
    counts: dict[str, int] = {}
    for code in valid:
        label = WMO_WEATHER_CODES.get(code, "variable conditions")
        counts[label] = counts.get(label, 0) + 1
    top = sorted(counts.items(), key=lambda x: x[1], reverse=True)[:2]
    return ", ".join(label for label, _ in top)


@tool
def get_weather_forecast(city: str, date_or_month: str) -> dict[str, Any]:
    """Get weather forecast or typical seasonal weather for a city and date or month.

    Args:
        city: Name of the destination city (e.g., 'Tokyo', 'Reykjavik').
        date_or_month: A month name (e.g., 'November', 'July') or specific date (e.g., '2026-12-15', 'tomorrow').
    """
    start = time.perf_counter()
    city_clean = (city or "").strip()
    date_clean = (date_or_month or "").strip()

    if not city_clean or not date_clean:
        return {"error": "Both 'city' and 'date_or_month' are required."}

    try:
        mode, start_date, end_date = _parse_date_or_month(date_clean)

        with httpx.Client(timeout=settings.weather_api_timeout) as client:
            location = _geocode_city(client, city_clean)
            if not location:
                return {"error": f"Unknown or unsupported city: '{city_clean}'."}

            url = FORECAST_URL if mode == "forecast" else ARCHIVE_URL
            params = {
                "latitude": location["latitude"],
                "longitude": location["longitude"],
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
                "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,weather_code",
                "timezone": "auto",
            }
            resp = client.get(url, params=params)
            resp.raise_for_status()
            daily = resp.json().get("daily", {})

        mins = [t for t in daily.get("temperature_2m_min", []) if t is not None]
        maxs = [t for t in daily.get("temperature_2m_max", []) if t is not None]
        precip = [p for p in daily.get("precipitation_sum", []) if p is not None]
        codes = daily.get("weather_code", [])

        if not mins or not maxs:
            return {"error": f"Incomplete weather data returned for {city_clean} ({date_clean})."}

        result = {
            "city": location["name"],
            "country": location.get("country", ""),
            "query_period": date_clean,
            "data_source": "live_forecast" if mode == "forecast" else f"historical_typical ({start_date.year})",
            "conditions": _summarize_conditions(codes),
            "temp_range_c": [round(min(mins), 1), round(max(maxs), 1)],
            "avg_daily_precip_mm": round(sum(precip) / len(precip), 1) if precip else 0.0,
        }

        log_event(
            logger,
            "tool_call_complete",
            tool="get_weather_forecast",
            args={"city": city_clean, "date_or_month": date_clean},
            result=result,
            latency_ms=round((time.perf_counter() - start) * 1000, 2),
        )
        return result

    except ValueError as exc:
        log_event(logger, "tool_validation_error", level="WARNING", tool="get_weather_forecast", error=str(exc))
        return {"error": str(exc)}
    except httpx.TimeoutException:
        log_event(logger, "tool_timeout", level="ERROR", tool="get_weather_forecast", city=city_clean)
        return {"error": f"Weather service timed out while fetching data for {city_clean}. Please try again."}
    except httpx.HTTPError as exc:
        log_event(logger, "tool_http_error", level="ERROR", tool="get_weather_forecast", error=str(exc))
        return {"error": f"Weather service request failed: {exc}"}