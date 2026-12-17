"""Weather fetching and HTTP retry utilities (Open-Meteo with wttr.in fallback)."""

import json
import logging
import socket
import time
import warnings
from typing import Any, Dict, List, Optional, Tuple

# Silence false-positive warning when global chardet >= 6 is installed alongside
# a compatible charset_normalizer version.
warnings.filterwarnings(
    "ignore",
    message=r"urllib3 .* or chardet .* doesn't match a supported version!",
    module=r"requests(\.__init__)?",
)
import requests  # noqa: E402
import urllib3.util.connection as urllib3_cn  # noqa: E402

from config import DEFAULT_HTTP_HEADERS, REQUEST_TIMEOUT_SECONDS  # noqa: E402

logger = logging.getLogger(__name__)

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
WTTR_URL = "https://wttr.in/{lat},{lon}"

# WMO weather interpretation codes -> (short label, detailed description)
WMO_WEATHER_CODES: Dict[int, Tuple[str, str]] = {
    0: ("Clear", "Clear sky"),
    1: ("Mainly Clear", "Mainly clear"),
    2: ("Partly Cloudy", "Partly cloudy"),
    3: ("Overcast", "Overcast"),
    45: ("Fog", "Fog"),
    48: ("Fog", "Depositing rime fog"),
    51: ("Drizzle", "Light drizzle"),
    53: ("Drizzle", "Moderate drizzle"),
    55: ("Drizzle", "Dense drizzle"),
    56: ("Freezing Drizzle", "Light freezing drizzle"),
    57: ("Freezing Drizzle", "Dense freezing drizzle"),
    61: ("Rain", "Slight rain"),
    63: ("Rain", "Moderate rain"),
    65: ("Heavy Rain", "Heavy rain"),
    66: ("Freezing Rain", "Light freezing rain"),
    67: ("Freezing Rain", "Heavy freezing rain"),
    71: ("Snow", "Slight snow fall"),
    73: ("Snow", "Moderate snow fall"),
    75: ("Heavy Snow", "Heavy snow fall"),
    77: ("Snow Grains", "Snow grains"),
    80: ("Showers", "Slight rain showers"),
    81: ("Showers", "Moderate rain showers"),
    82: ("Heavy Showers", "Violent rain showers"),
    85: ("Snow Showers", "Slight snow showers"),
    86: ("Snow Showers", "Heavy snow showers"),
    95: ("Thunderstorm", "Thunderstorm"),
    96: ("Thunderstorm", "Thunderstorm with slight hail"),
    99: ("Thunderstorm", "Thunderstorm with heavy hail"),
}

THUNDERSTORM_CODES = {95, 96, 99}
FOG_CODES = {45, 48}


def _fetch_text(
    url: str,
    params: Optional[Dict[str, Any]],
    service_name: str,
    retries: int = 3,
) -> str:
    """Perform an HTTP GET with retries and IPv4 fallback, returning response text."""
    last_exc: Optional[Exception] = None
    orig_gai_family = urllib3_cn.allowed_gai_family

    for attempt in range(1, retries + 1):
        try:
            if attempt >= 2:
                urllib3_cn.allowed_gai_family = lambda: socket.AF_INET
            response = requests.get(
                url,
                params=params,
                headers=DEFAULT_HTTP_HEADERS,
                timeout=REQUEST_TIMEOUT_SECONDS,
            )
            response.raise_for_status()
            return response.text
        except requests.RequestException as exc:
            last_exc = exc
            if attempt < retries:
                time.sleep(1.5 * attempt)
        finally:
            urllib3_cn.allowed_gai_family = orig_gai_family

    detail = str(last_exc)
    if "NameResolutionError" in detail or "getaddrinfo failed" in detail:
        raise RuntimeError(
            f"DNS lookup failed for {service_name} after {retries} attempts: {detail}"
        ) from last_exc
    raise RuntimeError(f"Failed to reach {service_name}: {detail}") from last_exc


def _fetch_json(
    url: str,
    params: Optional[Dict[str, Any]],
    service_name: str,
    retries: int = 3,
) -> Dict[str, Any]:
    """Perform an HTTP GET with retries and parse the JSON response."""
    raw_text = _fetch_text(url, params, service_name, retries=retries)
    try:
        return json.loads(raw_text)
    except ValueError as exc:
        raise RuntimeError(f"{service_name} returned invalid JSON.") from exc


def describe_weather_code(code: Optional[int]) -> Tuple[str, str]:
    """Return (short_label, detailed_description) for a WMO weather code."""
    if code is None:
        return ("Weather Update", "Conditions unavailable")
    return WMO_WEATHER_CODES.get(
        int(code), (f"Code {code}", f"Weather code {code}")
    )


def _fetch_weather_open_meteo(lat: float, lon: float) -> Dict[str, Any]:
    """Fetch current, hourly, and today's forecast weather from Open-Meteo."""
    params = {
        "latitude": lat,
        "longitude": lon,
        "current": (
            "temperature_2m,relative_humidity_2m,apparent_temperature,"
            "weather_code,wind_speed_10m,uv_index"
        ),
        "hourly": (
            "temperature_2m,precipitation_probability,precipitation,"
            "weather_code,uv_index"
        ),
        "daily": (
            "weather_code,temperature_2m_max,temperature_2m_min,"
            "uv_index_max,precipitation_sum,precipitation_probability_max"
        ),
        "timezone": "Asia/Kolkata",
        "forecast_days": 1,
    }

    data = _fetch_json(OPEN_METEO_URL, params, "Open-Meteo")
    current = data.get("current")
    daily = data.get("daily")
    if not current or not daily:
        raise RuntimeError("Open-Meteo response is missing 'current' or 'daily' data.")

    weather_code = current.get("weather_code")
    short_label, description = describe_weather_code(weather_code)

    def _first(items: Optional[List[Any]], default: Any = 0) -> Any:
        return items[0] if items else default

    hourly_raw = data.get("hourly") or {}
    times = hourly_raw.get("time") or []
    h_temps = hourly_raw.get("temperature_2m") or []
    h_probs = hourly_raw.get("precipitation_probability") or []
    h_precips = hourly_raw.get("precipitation") or []
    h_codes = hourly_raw.get("weather_code") or []
    h_uvs = hourly_raw.get("uv_index") or []

    hourly_slots: List[Dict[str, Any]] = []
    for idx, ts in enumerate(times):
        try:
            hour = int(str(ts).split("T", 1)[1].split(":", 1)[0])
        except (IndexError, ValueError):
            hour = idx % 24
        hourly_slots.append(
            {
                "hour": hour,
                "temp_c": h_temps[idx] if idx < len(h_temps) else None,
                "rain_prob_pct": h_probs[idx] if idx < len(h_probs) else 0,
                "rain_mm": h_precips[idx] if idx < len(h_precips) else 0.0,
                "weather_code": h_codes[idx] if idx < len(h_codes) else None,
                "uv_index": h_uvs[idx] if idx < len(h_uvs) else 0.0,
            }
        )

    return {
        "temperature_c": current.get("temperature_2m"),
        "feels_like_c": current.get("apparent_temperature"),
        "humidity_pct": current.get("relative_humidity_2m"),
        "wind_kmh": current.get("wind_speed_10m"),
        "current_uv": current.get("uv_index"),
        "weather_code": weather_code,
        "condition_short": short_label,
        "condition_desc": description,
        "temp_min_c": _first(daily.get("temperature_2m_min")),
        "temp_max_c": _first(daily.get("temperature_2m_max")),
        "rain_prob_pct": _first(daily.get("precipitation_probability_max"), 0) or 0,
        "rain_mm": _first(daily.get("precipitation_sum"), 0.0) or 0.0,
        "uv_index_max": _first(daily.get("uv_index_max"), 0.0) or 0.0,
        "hourly": hourly_slots,
        "provider": "Open-Meteo",
    }


def _map_description_to_wmo_code(description: str) -> Tuple[int, str]:
    """Map a text weather description to an approximate WMO code and short label."""
    lower = description.lower()
    if "thunder" in lower:
        return (95, "Thunderstorm")
    if "fog" in lower or "mist" in lower:
        return (45, "Fog")
    if "heavy rain" in lower or "torrential" in lower:
        return (65, "Heavy Rain")
    if "rain" in lower or "shower" in lower:
        return (61, "Rain")
    if "drizzle" in lower:
        return (51, "Drizzle")
    if "overcast" in lower or "cloud" in lower:
        return (3, description)
    return (0, description or "Clear")


def _fetch_weather_wttr(lat: float, lon: float) -> Dict[str, Any]:
    """Fallback weather fetch from wttr.in (free, no API key) if Open-Meteo fails."""
    url = WTTR_URL.format(lat=lat, lon=lon)
    data = _fetch_json(url, {"format": "j1"}, "wttr.in", retries=2)

    current_list = data.get("current_condition") or []
    daily_list = data.get("weather") or []
    if not current_list or not daily_list:
        raise RuntimeError("wttr.in response is missing current or daily forecast data.")

    current = current_list[0]
    today = daily_list[0]
    hourly = today.get("hourly") or []

    desc_list = current.get("weatherDesc") or []
    description = (desc_list[0].get("value") if desc_list else "") or "Weather Update"
    weather_code, short_label = _map_description_to_wmo_code(description)

    temp_c = float(current.get("temp_C", 0))
    feels_like_c = float(current.get("FeelsLikeC", temp_c))
    humidity_pct = int(float(current.get("humidity", 0)))
    wind_kmh = float(current.get("windspeedKmph", 0))

    rain_prob_pct = max(
        (int(float(h.get("chanceofrain", 0))) for h in hourly), default=0
    )
    rain_mm = round(sum(float(h.get("precipMM", 0)) for h in hourly), 1)
    uv_values = [
        float(h["uvIndex"]) for h in hourly if h.get("uvIndex") is not None
    ]
    uv_index_max = max(
        uv_values,
        default=float(today.get("uvIndex") or current.get("uvIndex") or 0),
    )

    hourly_slots: List[Dict[str, Any]] = []
    for h in hourly:
        try:
            hour = int(h.get("time", 0)) // 100
        except (TypeError, ValueError):
            hour = 0
        hourly_slots.append(
            {
                "hour": hour,
                "temp_c": float(h["tempC"]) if h.get("tempC") is not None else None,
                "rain_prob_pct": int(float(h.get("chanceofrain", 0))),
                "rain_mm": float(h.get("precipMM", 0)),
                "weather_code": None,
                "uv_index": float(h.get("uvIndex", 0) or 0),
            }
        )

    return {
        "temperature_c": temp_c,
        "feels_like_c": feels_like_c,
        "humidity_pct": humidity_pct,
        "wind_kmh": wind_kmh,
        "current_uv": float(current["uvIndex"]) if current.get("uvIndex") is not None else None,
        "weather_code": weather_code,
        "condition_short": short_label,
        "condition_desc": description,
        "temp_min_c": float(today.get("mintempC", temp_c)),
        "temp_max_c": float(today.get("maxtempC", temp_c)),
        "rain_prob_pct": rain_prob_pct,
        "rain_mm": rain_mm,
        "uv_index_max": uv_index_max,
        "hourly": hourly_slots,
        "provider": "wttr.in (fallback)",
    }


def fetch_weather(lat: float, lon: float) -> Dict[str, Any]:
    """Fetch current and today's forecast weather (Open-Meteo with wttr.in fallback)."""
    try:
        return _fetch_weather_open_meteo(lat, lon)
    except RuntimeError as primary_exc:
        logger.warning("%s. Trying wttr.in fallback...", primary_exc)
        try:
            return _fetch_weather_wttr(lat, lon)
        except RuntimeError as fallback_exc:
            raise RuntimeError(
                f"{primary_exc} | Fallback failed: {fallback_exc}"
            ) from fallback_exc
