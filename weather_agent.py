"""Morning Weather & News Email Agent (Headless / GitHub Actions Ready).

Reads configuration from environment variables (optionally via .env if present),
fetches weather for LOCATION_NAME / HOME_LAT / HOME_LON (Open-Meteo with wttr.in
fallback), builds condition-matched precautions, fetches Top 2 International and
Top 2 India news items from free RSS feeds, and sends a multipart plain-text +
HTML brief via SMTP.
"""

import html
import json
import os
import re
import smtplib
import socket
import ssl
import sys
import time
import warnings
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# Silence false-positive warning when global chardet >= 6 is installed alongside
# a compatible charset_normalizer version.
warnings.filterwarnings(
    "ignore",
    message=r"urllib3 .* or chardet .* doesn't match a supported version!",
    module=r"requests(\.__init__)?",
)
import requests
import urllib3.util.connection as urllib3_cn

try:
    from dotenv import load_dotenv
except ImportError:  # python-dotenv is optional in CI environments
    load_dotenv = None

REQUEST_TIMEOUT_SECONDS = 10
SMTP_TIMEOUT_SECONDS = 30
DEFAULT_HTTP_HEADERS = {
    "User-Agent": "MorningWeatherNewsAgent/1.0",
    "Accept": "application/json, application/xml, text/xml, */*",
    "Connection": "close",
}

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
WTTR_URL = "https://wttr.in/{lat},{lon}"

INTERNATIONAL_NEWS_FEEDS: List[Tuple[str, str]] = [
    ("BBC World News", "https://feeds.bbci.co.uk/news/world/rss.xml"),
    ("Al Jazeera", "https://www.aljazeera.com/xml/rss/all.xml"),
]

INDIA_NEWS_FEEDS: List[Tuple[str, str]] = [
    ("The Hindu", "https://www.thehindu.com/news/national/feeder/default.rss"),
    ("Times of India", "https://timesofindia.indiatimes.com/rssfeeds/-2128936835.cms"),
    ("NDTV", "https://feeds.feedburner.com/ndtvnews-india-news"),
]

PLACEHOLDER_VALUES = {
    "your.email@gmail.com",
    "your_16_char_gmail_app_password",
}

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


def get_ist_now() -> datetime:
    """Return the current datetime in the Asia/Kolkata timezone."""
    try:
        return datetime.now(ZoneInfo("Asia/Kolkata"))
    except ZoneInfoNotFoundError:
        return datetime.now(timezone(timedelta(hours=5, minutes=30)))


def parse_optional_float(value: Optional[str], field_name: str) -> Optional[float]:
    """Parse an optional numeric environment variable into a float."""
    if value is None or not value.strip():
        return None
    try:
        return float(value.strip())
    except ValueError as exc:
        raise ValueError(f"Invalid numeric value for {field_name}: {value!r}") from exc


def parse_smtp_port(value: Optional[str]) -> int:
    """Parse SMTP_PORT from environment with a default of 587."""
    if value is None or not value.strip():
        return 587
    try:
        port = int(value.strip())
    except ValueError as exc:
        raise ValueError(f"Invalid SMTP_PORT value: {value!r}") from exc
    if not (1 <= port <= 65535):
        raise ValueError(f"SMTP_PORT out of valid range (1-65535): {port}")
    return port


def load_config() -> Dict[str, Any]:
    """Load configuration from environment variables (and optional .env file)."""
    env_path = Path(__file__).resolve().parent / ".env"
    if load_dotenv is not None and env_path.exists():
        load_dotenv(dotenv_path=env_path)

    return {
        "smtp_host": (os.getenv("SMTP_HOST") or "smtp.gmail.com").strip(),
        "smtp_port": parse_smtp_port(os.getenv("SMTP_PORT")),
        "smtp_user": os.getenv("SMTP_USER", "").strip(),
        "smtp_password": os.getenv("SMTP_PASSWORD", "").strip(),
        "email_to": os.getenv("EMAIL_TO", "").strip(),
        "location_name": os.getenv("LOCATION_NAME", "").strip(),
        "home_lat": parse_optional_float(os.getenv("HOME_LAT"), "HOME_LAT"),
        "home_lon": parse_optional_float(os.getenv("HOME_LON"), "HOME_LON"),
    }


def get_location(config: Dict[str, Any]) -> Dict[str, Any]:
    """Validate and return location from LOCATION_NAME, HOME_LAT, and HOME_LON."""
    missing = []
    name = (config.get("location_name") or "").strip()
    lat = config.get("home_lat")
    lon = config.get("home_lon")

    if not name:
        missing.append("LOCATION_NAME")
    if lat is None:
        missing.append("HOME_LAT")
    if lon is None:
        missing.append("HOME_LON")

    if missing:
        raise ValueError(
            "Missing required location environment variable(s): "
            + ", ".join(missing)
        )

    return {"name": name, "lat": float(lat), "lon": float(lon)}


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
    """Perform an HTTP GET with retries and parse JSON response."""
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
        print(f"Warning: {primary_exc}. Trying wttr.in fallback...")
        try:
            return _fetch_weather_wttr(lat, lon)
        except RuntimeError as fallback_exc:
            raise RuntimeError(
                f"{primary_exc} | Fallback failed: {fallback_exc}"
            ) from fallback_exc


def _fmt_hour(hour: int) -> str:
    """Format an integer 0..24 hour as 12-hour clock e.g. 11:00 AM."""
    normalized = hour % 24
    suffix = "AM" if normalized < 12 else "PM"
    display = normalized % 12 or 12
    return f"{display}:00 {suffix}"


def _format_hour_window(hours: List[int]) -> str:
    """Format a list of hours into a readable range like '11:00 AM - 2:00 PM'."""
    if not hours:
        return ""
    ordered = sorted(set(hours))
    start = ordered[0]
    end = min(23, ordered[-1] + 1)
    if start == end:
        return _fmt_hour(start)
    return f"{_fmt_hour(start)} - {_fmt_hour(end)}"


def generate_precautions(weather: Dict[str, Any]) -> List[str]:
    """Generate practical, decision-ready weather precautions from current & hourly data."""
    tips: List[str] = []

    code = weather.get("weather_code")
    feels_like = weather.get("feels_like_c") or 0
    temp_min = weather.get("temp_min_c")
    temp_max = weather.get("temp_max_c")
    humidity = weather.get("humidity_pct") or 0
    uv_index = weather.get("uv_index_max") or 0
    current_uv = weather.get("current_uv")
    wind_kmh = weather.get("wind_kmh") or 0
    rain_prob = weather.get("rain_prob_pct") or 0
    rain_mm = weather.get("rain_mm") or 0
    hourly = weather.get("hourly") or []

    significant_rain_codes = {61, 63, 65, 66, 67, 80, 81, 82}
    drizzle_codes = {51, 53, 55, 56, 57}

    rain_hours = [
        h["hour"]
        for h in hourly
        if (h.get("rain_prob_pct") or 0) >= 35
        or (h.get("rain_mm") or 0) >= 0.3
        or (h.get("weather_code") in (significant_rain_codes | drizzle_codes | THUNDERSTORM_CODES))
    ]
    rain_window = _format_hour_window(rain_hours)

    is_heavy_or_steady_rain = (
        (code in significant_rain_codes)
        or (code in THUNDERSTORM_CODES)
        or (rain_prob >= 50)
        or (rain_mm >= 2.5)
    )
    is_light_rain = (not is_heavy_or_steady_rain) and (
        (code in drizzle_codes) or (rain_prob >= 30) or (rain_mm >= 0.5)
    )

    if is_heavy_or_steady_rain:
        when = f" around {rain_window}" if rain_window else ""
        tips.append(
            f"Umbrella: Carry an umbrella or raincoat{when} ({rain_prob}% chance, "
            f"{rain_mm} mm) — wear non-slip footwear and keep electronics in a waterproof pouch."
        )
    elif is_light_rain:
        when = f" around {rain_window}" if rain_window else ""
        tips.append(
            f"Umbrella: Light rain possible{when} ({rain_prob}% chance, {rain_mm} mm) "
            "— pack a compact umbrella just in case."
        )
    elif hourly:
        tips.append(
            f"Umbrella: Not needed today (max {rain_prob}% rain chance, {rain_mm} mm) "
            "— dry weather expected."
        )

    storm_hours = [h["hour"] for h in hourly if h.get("weather_code") in THUNDERSTORM_CODES]
    if code in THUNDERSTORM_CODES or storm_hours:
        storm_window = _format_hour_window(storm_hours)
        when = f" ({storm_window})" if storm_window else ""
        tips.append(
            f"Storm alert: Thunderstorms expected{when} — avoid open areas, water bodies, "
            "and tall trees; stay indoors during storm hours."
        )

    if wind_kmh >= 40:
        tips.append(
            f"Wind alert: Strong winds ({wind_kmh:.1f} km/h) — watch for falling branches "
            "or loose debris outdoors."
        )

    if code in FOG_CODES:
        tips.append(
            "Visibility: Foggy conditions — expect low outdoor visibility and wear bright "
            "or visible clothing."
        )

    uv_hours = [h["hour"] for h in hourly if (h.get("uv_index") or 0) >= 6]
    uv_window = _format_hour_window(uv_hours)
    if uv_index >= 6:
        if (
            current_uv is not None
            and current_uv < 3
            and (code in {3, 45, 48} or is_heavy_or_steady_rain)
        ):
            peak_note = f" (peaking {uv_window} if skies clear)" if uv_window else ""
            tips.append(
                f"Sun / UV: UV is currently low ({current_uv:.1f}) under cloud cover"
                f"{peak_note} — sunscreen only needed if heading out into direct midday sun."
            )
        elif uv_window:
            tips.append(
                f"Sun / UV: Peak UV ({uv_index:.1f}) is between {uv_window} — use SPF 30+ "
                "sunscreen and sunglasses if outdoors then; low UV outside those hours."
            )
        else:
            tips.append(
                f"Sun / UV: High UV index ({uv_index:.1f}) — apply SPF 30+ sunscreen and "
                "wear UV-protective sunglasses during midday."
            )

    if feels_like >= 38:
        tips.append(
            f"Heat & hydration: Extreme heat (feels like {feels_like:.1f}°C) — wear loose "
            "cotton clothes, carry water, and avoid direct sun from 12:00 PM - 3:00 PM."
        )
    elif feels_like >= 33 or (temp_max is not None and temp_max >= 32 and humidity >= 70):
        tips.append(
            f"Clothing & hydration: Warm and humid (feels like {feels_like:.1f}°C, "
            f"{humidity}% humidity) — wear breathable cottons and carry water."
        )
    elif temp_min is not None and temp_min < 20:
        tips.append(
            f"Clothing: Cool morning/evening ({temp_min}°C) warming to {temp_max}°C — "
            "carry a light layer or jacket."
        )
    elif hourly and not is_heavy_or_steady_rain:
        tips.append(
            f"Clothing: Comfortable temperatures ({temp_min}°C - {temp_max}°C) — regular "
            "everyday wear is fine."
        )

    if not tips:
        return ["No special precautions needed."]

    return tips


def _clean_text(raw: str, max_len: int = 0) -> str:
    """Strip HTML tags, decode entities, normalize whitespace, and optionally truncate."""
    if not raw:
        return ""
    unescaped = html.unescape(raw)
    no_tags = re.sub(r"<[^>]+>", " ", unescaped)
    normalized = re.sub(r"\s+", " ", no_tags).strip()
    if max_len > 0 and len(normalized) > max_len:
        cut = normalized[: max_len - 3].rsplit(" ", 1)[0].rstrip(".,;:")
        if len(cut) < max_len // 2:
            cut = normalized[: max_len - 3].strip()
        return f"{cut}..."
    return normalized


def _strip_ns(tag: str) -> str:
    """Return local XML tag name without namespace prefix."""
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _parse_rss_items(
    xml_text: str, source_name: str, limit: int = 2
) -> List[Dict[str, str]]:
    """Parse up to `limit` items from an RSS 2.0 or Atom XML string."""
    root = ET.fromstring(xml_text)
    items: List[Dict[str, str]] = []

    rss_items = root.findall(".//item")
    if rss_items:
        for item in rss_items:
            title = _clean_text(item.findtext("title") or "")
            summary = _clean_text(
                item.findtext("description") or item.findtext("summary") or "",
                max_len=160,
            )
            link = (item.findtext("link") or "").strip()
            if title and link.startswith(("http://", "https://")):
                items.append(
                    {
                        "title": title,
                        "summary": summary or "Read the full story at the link.",
                        "source": source_name,
                        "link": link,
                    }
                )
            if len(items) >= limit:
                break
        return items

    # Atom fallback (<entry>)
    for elem in root.iter():
        if _strip_ns(elem.tag) != "entry":
            continue
        title = ""
        summary = ""
        link = ""
        for child in elem:
            local = _strip_ns(child.tag)
            if local == "title" and child.text:
                title = _clean_text(child.text)
            elif local in {"summary", "content"} and child.text and not summary:
                summary = _clean_text(child.text, max_len=160)
            elif local == "link":
                href = (child.attrib.get("href") or child.text or "").strip()
                if href.startswith(("http://", "https://")) and not link:
                    link = href
        if title and link:
            items.append(
                {
                    "title": title,
                    "summary": summary or "Read the full story at the link.",
                    "source": source_name,
                    "link": link,
                }
            )
        if len(items) >= limit:
            break

    return items


def fetch_news_section(
    feeds: List[Tuple[str, str]], limit: int = 2
) -> List[Dict[str, str]]:
    """Fetch top `limit` news items, trying fallback RSS feeds cleanly."""
    for source_name, url in feeds:
        try:
            xml_text = _fetch_text(url, None, f"{source_name} RSS", retries=2)
            items = _parse_rss_items(xml_text, source_name, limit=limit)
            if items:
                return items
            print(f"Warning: {source_name} RSS returned 0 items. Trying next feed...")
        except Exception as exc:
            print(f"Warning: Could not load {source_name} RSS ({exc}). Trying next feed...")
    return []


def fetch_all_news() -> Dict[str, List[Dict[str, str]]]:
    """Fetch Top 2 International and Top 2 India news items without ever crashing."""
    return {
        "international": fetch_news_section(INTERNATIONAL_NEWS_FEEDS, limit=2),
        "india": fetch_news_section(INDIA_NEWS_FEEDS, limit=2),
    }


def build_subject(location_name: str, now_ist: datetime) -> str:
    """Build email subject line e.g. 'Morning Brief - Coimbatore - 17 Dec 2026'."""
    return f"Morning Brief - {location_name} - {now_ist.strftime('%d %b %Y')}"


def _format_news_plain(items: List[Dict[str, str]]) -> List[str]:
    """Format a news section as plain-text lines."""
    if not items:
        return ["News unavailable today"]
    lines: List[str] = []
    for idx, item in enumerate(items, start=1):
        lines.append(f"{idx}. {item['title']} ({item['source']})")
        lines.append(f"   {item['summary']}")
        lines.append(f"   {item['link']}")
    return lines


def build_plain_text(
    location: Dict[str, Any],
    weather: Dict[str, Any],
    precautions: List[str],
    news: Dict[str, List[Dict[str, str]]],
    now_ist: datetime,
) -> str:
    """Render the morning brief as plain text."""
    date_time_str = now_ist.strftime("%A, %d %b %Y at %I:%M %p IST")
    lines = [
        f"Morning Brief - {location['name']}",
        f"Date & Time: {date_time_str}",
        "",
        "=== WEATHER ===",
        f"Condition:       {weather['condition_desc']}",
        f"Current Temp:    {weather['temperature_c']}°C (Feels like {weather['feels_like_c']}°C)",
        f"Today's Range:   {weather['temp_min_c']}°C - {weather['temp_max_c']}°C",
        f"Humidity:        {weather['humidity_pct']}%",
        f"Wind Speed:      {weather['wind_kmh']} km/h",
        f"Rain Chance/Vol: {weather['rain_prob_pct']}% / {weather['rain_mm']} mm",
        f"Max UV Index:    {weather['uv_index_max']}",
        "",
        "=== PRECAUTIONS ===",
    ]
    for tip in precautions:
        lines.append(f"- {tip}")

    lines.extend(["", "=== INTERNATIONAL NEWS ==="])
    lines.extend(_format_news_plain(news.get("international", [])))

    lines.extend(["", "=== INDIA NEWS ==="])
    lines.extend(_format_news_plain(news.get("india", [])))

    return "\n".join(lines)


def _format_news_html(items: List[Dict[str, str]]) -> str:
    """Format a news section as inline-styled HTML."""
    if not items:
        return '<p style="margin:0;color:#6E5870;font-size:14px;">News unavailable today</p>'
    blocks: List[str] = []
    for item in items:
        title = html.escape(item["title"])
        summary = html.escape(item["summary"])
        source = html.escape(item["source"])
        link = html.escape(item["link"], quote=True)
        blocks.append(
            f"""
            <div style="margin-bottom:12px;padding-bottom:10px;border-bottom:1px solid #B7D0CC;">
              <p style="margin:0 0 4px 0;font-size:14px;font-weight:600;color:#2B1D2C;">
                <a href="{link}" style="color:#774D78;text-decoration:none;">{title}</a>
              </p>
              <p style="margin:0 0 4px 0;font-size:13px;line-height:1.45;color:#2B1D2C;">{summary}</p>
              <p style="margin:0;font-size:12px;color:#6E5870;">Source: {source}</p>
            </div>
            """
        )
    return "".join(blocks)


def build_html(
    location: Dict[str, Any],
    weather: Dict[str, Any],
    precautions: List[str],
    news: Dict[str, List[Dict[str, str]]],
    now_ist: datetime,
) -> str:
    """Render the morning brief as an email-safe solid-color HTML document."""
    date_time_str = html.escape(now_ist.strftime("%A, %d %b %Y &bull; %I:%M %p IST"))
    loc_name = html.escape(str(location["name"]))

    precautions_items = "".join(
        f'<li style="margin-bottom:6px;color:#2B1D2C;">{html.escape(tip)}</li>'
        for tip in precautions
    )
    intl_html = _format_news_html(news.get("international", []))
    india_html = _format_news_html(news.get("india", []))

    return f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><title>Morning Brief</title></head>
<body style="margin:0;padding:0;background:#F1E3C4;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Arial,sans-serif;color:#2B1D2C;">
  <table width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="#F1E3C4" style="background:#F1E3C4;">
    <tr>
      <td align="center" style="padding:20px 12px;">
        <div style="max-width:600px;margin:0 auto;background:#FFFFFF;border-radius:12px;overflow:hidden;border:1px solid #B7D0CC;text-align:left;">
          <div style="background:#774D78;color:#FFFFFF;padding:20px 24px;border-bottom:4px solid #B7D0CC;">
            <h1 style="margin:0;font-size:20px;font-weight:600;color:#FFFFFF;">Morning Weather &amp; News Brief</h1>
            <p style="margin:6px 0 0 0;font-size:13px;color:#F1E3C4;">{loc_name} &bull; {date_time_str}</p>
          </div>

          <div style="padding:20px 24px;background:#FFFFFF;color:#2B1D2C;">
            <h2 style="margin:0 0 10px 0;font-size:16px;color:#774D78;border-bottom:1px solid #AF8EB1;padding-bottom:6px;">Weather</h2>
            <p style="margin:0 0 10px 0;font-size:15px;color:#2B1D2C;">
              <strong>{html.escape(str(weather['condition_desc']))}</strong> &mdash;
              <strong>{weather['temperature_c']}&deg;C</strong>
              <span style="color:#6E5870;">(feels like {weather['feels_like_c']}&deg;C)</span>
            </p>
            <table style="width:100%;border-collapse:collapse;font-size:14px;margin-bottom:20px;color:#2B1D2C;">
              <tr><td style="padding:4px 0;color:#6E5870;">Today's min / max</td>
                  <td style="padding:4px 0;text-align:right;">{weather['temp_min_c']}&deg;C / {weather['temp_max_c']}&deg;C</td></tr>
              <tr><td style="padding:4px 0;color:#6E5870;">Humidity</td>
                  <td style="padding:4px 0;text-align:right;">{weather['humidity_pct']}%</td></tr>
              <tr><td style="padding:4px 0;color:#6E5870;">Wind speed</td>
                  <td style="padding:4px 0;text-align:right;">{weather['wind_kmh']} km/h</td></tr>
              <tr><td style="padding:4px 0;color:#6E5870;">Rain probability / amount</td>
                  <td style="padding:4px 0;text-align:right;">{weather['rain_prob_pct']}% / {weather['rain_mm']} mm</td></tr>
              <tr><td style="padding:4px 0;color:#6E5870;">Max UV index</td>
                  <td style="padding:4px 0;text-align:right;">{weather['uv_index_max']}</td></tr>
            </table>

            <h2 style="margin:0 0 10px 0;font-size:16px;color:#774D78;border-bottom:1px solid #AF8EB1;padding-bottom:6px;">Precautions</h2>
            <ul style="margin:0 0 20px 0;padding-left:20px;font-size:14px;line-height:1.5;color:#2B1D2C;">
              {precautions_items}
            </ul>

            <h2 style="margin:0 0 10px 0;font-size:16px;color:#774D78;border-bottom:1px solid #AF8EB1;padding-bottom:6px;">International News</h2>
            <div style="margin-bottom:16px;">
              {intl_html}
            </div>

            <h2 style="margin:0 0 10px 0;font-size:16px;color:#774D78;border-bottom:1px solid #AF8EB1;padding-bottom:6px;">India News</h2>
            <div>
              {india_html}
            </div>
          </div>
        </div>
      </td>
    </tr>
  </table>
</body>
</html>"""


def parse_recipients(email_to: str) -> List[str]:
    """Split a comma-separated recipient string into clean email addresses."""
    return [addr.strip() for addr in email_to.split(",") if addr.strip()]


def _deliver_smtp(
    smtp_host: str,
    smtp_port: int,
    smtp_user: str,
    smtp_password: str,
    recipients: List[str],
    message: MIMEMultipart,
    context: ssl.SSLContext,
) -> None:
    """Connect, authenticate, and send MIME email over SSL (465) or STARTTLS."""
    if smtp_port == 465:
        with smtplib.SMTP_SSL(
            smtp_host, smtp_port, timeout=SMTP_TIMEOUT_SECONDS, context=context
        ) as server:
            server.login(smtp_user, smtp_password)
            server.sendmail(smtp_user, recipients, message.as_string())
    else:
        with smtplib.SMTP(
            smtp_host, smtp_port, timeout=SMTP_TIMEOUT_SECONDS
        ) as server:
            server.ehlo()
            server.starttls(context=context)
            server.ehlo()
            server.login(smtp_user, smtp_password)
            server.sendmail(smtp_user, recipients, message.as_string())


def send_email(
    config: Dict[str, Any],
    subject: str,
    plain_body: str,
    html_body: str,
) -> None:
    """Send multipart plain-text and HTML email via SMTP (STARTTLS 587 or SSL 465)."""
    smtp_host = config["smtp_host"]
    smtp_port = config["smtp_port"]
    smtp_user = config["smtp_user"]
    smtp_password = config["smtp_password"]
    if smtp_host.lower() == "smtp.gmail.com":
        smtp_password = smtp_password.replace(" ", "")
    recipients = parse_recipients(config["email_to"])

    missing = []
    if not smtp_host:
        missing.append("SMTP_HOST")
    if not smtp_user or smtp_user in PLACEHOLDER_VALUES:
        missing.append("SMTP_USER")
    if not smtp_password or smtp_password in PLACEHOLDER_VALUES:
        missing.append("SMTP_PASSWORD")
    if not recipients or any(r in PLACEHOLDER_VALUES for r in recipients):
        missing.append("EMAIL_TO")

    if missing:
        raise ValueError(
            "Missing or placeholder SMTP environment variable(s): "
            + ", ".join(missing)
        )

    if " " in smtp_user or "@" not in smtp_user:
        raise ValueError("Invalid SMTP_USER email format (remove spaces and include '@').")
    for addr in recipients:
        if " " in addr or "@" not in addr:
            raise ValueError("Invalid recipient email format in EMAIL_TO.")

    message = MIMEMultipart("alternative")
    message["Subject"] = subject
    message["From"] = smtp_user
    message["To"] = ", ".join(recipients)
    message.attach(MIMEText(plain_body, "plain", "utf-8"))
    message.attach(MIMEText(html_body, "html", "utf-8"))

    context = ssl.create_default_context()

    try:
        _deliver_smtp(
            smtp_host, smtp_port, smtp_user, smtp_password, recipients, message, context
        )
    except smtplib.SMTPAuthenticationError as exc:
        raise RuntimeError(
            "SMTP authentication failed. Verify SMTP_USER and SMTP_PASSWORD "
            "(for Gmail, use a 16-character App Password)."
        ) from exc
    except (smtplib.SMTPServerDisconnected, ssl.SSLError, OSError) as exc:
        if smtp_port == 587:
            try:
                _deliver_smtp(
                    smtp_host, 465, smtp_user, smtp_password, recipients, message, context
                )
                return
            except smtplib.SMTPAuthenticationError as auth_exc:
                raise RuntimeError(
                    "SMTP authentication failed. Verify SMTP_USER and SMTP_PASSWORD "
                    "(for Gmail, use a 16-character App Password)."
                ) from auth_exc
            except (smtplib.SMTPException, ssl.SSLError, OSError) as fallback_exc:
                raise RuntimeError(
                    f"SMTP failed on port 587 ({exc}) and fallback SSL port 465 ({fallback_exc})."
                ) from fallback_exc
        raise RuntimeError(f"Failed to send email via SMTP: {exc}") from exc
    except smtplib.SMTPException as exc:
        raise RuntimeError(f"Failed to send email via SMTP: {exc}") from exc


def main() -> int:
    """Run the headless Morning Weather & News Email Agent."""
    try:
        config = load_config()
        location = get_location(config)
        now_ist = get_ist_now()

        print(f"Fetching weather for {location['name']}...")
        weather = fetch_weather(location["lat"], location["lon"])
        precautions = generate_precautions(weather)

        print("Fetching International and India news feeds...")
        news = fetch_all_news()

        subject = build_subject(location["name"], now_ist)
        plain_body = build_plain_text(location, weather, precautions, news, now_ist)
        html_body = build_html(location, weather, precautions, news, now_ist)

        print(f"Sending email ({subject})...")
        send_email(config, subject, plain_body, html_body)
        recipients = parse_recipients(config["email_to"])
        print(f"Morning brief sent successfully to {len(recipients)} recipient(s).")
        return 0
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
