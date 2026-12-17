"""Unit tests for plain-text and responsive HTML email building."""

from datetime import datetime
from zoneinfo import ZoneInfo

import email_builder


def _sample_weather() -> dict:
    return {
        "condition_desc": "Partly cloudy",
        "temperature_c": 26.0,
        "feels_like_c": 28.0,
        "temp_min_c": 21.0,
        "temp_max_c": 30.0,
        "humidity_pct": 65,
        "wind_kmh": 11.0,
        "rain_prob_pct": 15,
        "rain_mm": 0.0,
        "uv_index_max": 7.4,
    }


def _sample_news() -> dict:
    return {
        "international": [
            {
                "title": "World Story",
                "summary": "Brief world summary.",
                "source": "BBC World News",
                "link": "https://example.com/w",
            }
        ],
        "india": [],
    }


def test_build_subject_and_html_sections() -> None:
    now_ist = datetime(2026, 12, 17, 6, 30, tzinfo=ZoneInfo("Asia/Kolkata"))
    loc = {"name": "Coimbatore"}
    weather = _sample_weather()
    precautions = [
        "Sun / UV: Peak UV (7.4) is between 11:00 AM - 2:00 PM — use SPF 30+ sunscreen."
    ]
    news = _sample_news()

    subject = email_builder.build_subject("Coimbatore", now_ist)
    assert subject == "Morning Brief - Coimbatore - 17 Dec 2026"

    plain = email_builder.build_plain_text(loc, weather, precautions, news, now_ist)
    assert "Coimbatore | 17 Dec 2026 | 26.0°C - Partly cloudy" in plain
    assert "Sent by Morning Brief | 17 Dec 2026, 06:30 AM IST" in plain
    assert "Read more: https://example.com/w" in plain
    assert "News unavailable today" in plain

    html_out = email_builder.build_html(loc, weather, precautions, news, now_ist)
    assert "Coimbatore &bull; Thu, 17 Dec 2026 &bull; 26.0&deg;C &mdash; Partly cloudy" in html_out
    for card_label in ("Temp", "Feels like", "Rain", "UV", "Wind"):
        assert card_label in html_out
    assert "Sun / UV" in html_out
    assert "11:00 AM - 2:00 PM" in html_out
    assert "Read more &rarr;" in html_out
    assert "Sent by Morning Brief &bull; 17 Dec 2026, 06:30 AM IST" in html_out
    assert 'bgcolor="#F1E3C4"' in html_out
    assert "#774D78" in html_out


def test_build_email_when_weather_unavailable() -> None:
    now_ist = datetime(2026, 12, 17, 6, 30, tzinfo=ZoneInfo("Asia/Kolkata"))
    loc = {"name": "Coimbatore"}
    precautions = [
        "Notice: Weather unavailable today — check local conditions before stepping out."
    ]
    news = _sample_news()

    plain = email_builder.build_plain_text(loc, None, precautions, news, now_ist)
    assert "Weather unavailable today" in plain
    assert "World Story" in plain

    html_out = email_builder.build_html(loc, None, precautions, news, now_ist)
    assert "Weather unavailable today" in html_out
    assert "Sent by Morning Brief &bull; 17 Dec 2026, 06:30 AM IST" in html_out
