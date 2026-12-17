"""Rule-based weather precautions with hourly time windows and badge parsing."""

import re
from typing import Any, Dict, List, Optional

from weather import FOG_CODES, THUNDERSTORM_CODES

_TIME_WINDOW_RE = re.compile(
    r"\b\d{1,2}:00\s(?:AM|PM)(?:\s*-\s*\d{1,2}:00\s(?:AM|PM))?\b"
)


def _fmt_hour(hour: int) -> str:
    """Format an integer 0..23 hour as 12-hour clock text e.g. '11:00 AM'."""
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


def generate_precautions(weather: Optional[Dict[str, Any]]) -> List[str]:
    """Generate practical, decision-ready weather precautions from current & hourly data."""
    if weather is None:
        return [
            "Notice: Weather unavailable today — check local conditions before stepping out."
        ]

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
        or (
            h.get("weather_code")
            in (significant_rain_codes | drizzle_codes | THUNDERSTORM_CODES)
        )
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

    storm_hours = [
        h["hour"] for h in hourly if h.get("weather_code") in THUNDERSTORM_CODES
    ]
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
                "wear UV-protective sunglasses during midday (11:00 AM - 3:00 PM)."
            )

    if feels_like >= 38:
        tips.append(
            f"Heat & hydration: Extreme heat (feels like {feels_like:.1f}°C) — wear loose "
            "cotton clothes, carry water, and avoid direct sun from 12:00 PM - 3:00 PM."
        )
    elif feels_like >= 33 or (
        temp_max is not None and temp_max >= 32 and humidity >= 70
    ):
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


def parse_precaution_badge(tip: str) -> Dict[str, str]:
    """Split a precaution string into badge label, time window, and detail text."""
    cleaned = tip.strip()
    if cleaned == "No special precautions needed.":
        return {
            "label": "All clear",
            "time_range": "All day",
            "detail": cleaned,
        }

    if ":" in cleaned:
        prefix, rest = cleaned.split(":", 1)
        label = prefix.strip()
        detail = rest.strip()
    else:
        label = "Tip"
        detail = cleaned

    match = _TIME_WINDOW_RE.search(detail)
    time_range = match.group(0) if match else "Today"
    return {
        "label": label,
        "time_range": time_range,
        "detail": detail,
    }
