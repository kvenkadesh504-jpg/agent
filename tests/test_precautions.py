"""Unit tests for rule-based precautions and badge parsing."""

from precautions import generate_precautions, parse_precaution_badge


def test_hourly_rain_and_uv_decision_windows() -> None:
    hourly = [
        {"hour": 11, "uv_index": 6.5, "rain_prob_pct": 10, "rain_mm": 0.0, "weather_code": 1},
        {"hour": 12, "uv_index": 7.8, "rain_prob_pct": 15, "rain_mm": 0.0, "weather_code": 1},
        {"hour": 13, "uv_index": 7.2, "rain_prob_pct": 10, "rain_mm": 0.0, "weather_code": 1},
        {"hour": 16, "uv_index": 2.0, "rain_prob_pct": 70, "rain_mm": 3.5, "weather_code": 63},
        {"hour": 17, "uv_index": 1.0, "rain_prob_pct": 60, "rain_mm": 2.5, "weather_code": 61},
    ]
    tips = generate_precautions(
        {
            "weather_code": 2,
            "feels_like_c": 34.0,
            "humidity_pct": 72,
            "temp_min_c": 24.0,
            "temp_max_c": 32.0,
            "uv_index_max": 7.8,
            "current_uv": 5.0,
            "wind_kmh": 14.0,
            "rain_prob_pct": 70,
            "rain_mm": 6.0,
            "hourly": hourly,
        }
    )
    joined = " ".join(tips)
    assert "Umbrella:" in joined
    assert "4:00 PM - 6:00 PM" in joined
    assert "Peak UV (7.8) is between 11:00 AM - 2:00 PM" in joined
    assert "Clothing & hydration:" in joined


def test_cloudy_low_current_uv_and_dry_day() -> None:
    tips = generate_precautions(
        {
            "weather_code": 3,
            "feels_like_c": 27.0,
            "humidity_pct": 65,
            "temp_min_c": 23.0,
            "temp_max_c": 28.0,
            "uv_index_max": 7.2,
            "current_uv": 1.8,
            "wind_kmh": 12.0,
            "rain_prob_pct": 10,
            "rain_mm": 0.0,
            "hourly": [
                {"hour": 12, "uv_index": 7.2, "rain_prob_pct": 10, "rain_mm": 0.0, "weather_code": 3}
            ],
        }
    )
    joined = " ".join(tips)
    assert "Umbrella: Not needed today" in joined
    assert "UV is currently low (1.8) under cloud cover" in joined
    assert "Clothing: Comfortable temperatures" in joined


def test_extreme_hazards_without_traffic_tips() -> None:
    tips = generate_precautions(
        {
            "weather_code": 95,
            "feels_like_c": 39.0,
            "uv_index_max": 8.0,
            "wind_kmh": 45.0,
            "rain_prob_pct": 85,
            "rain_mm": 12.0,
        }
    )
    joined = " ".join(tips).lower()
    assert "storm alert" in joined
    assert "wind alert" in joined
    assert "12:00 pm - 3:00 pm" in joined
    assert "traffic" not in joined


def test_weather_unavailable_returns_notice() -> None:
    tips = generate_precautions(None)
    assert len(tips) == 1
    assert "Weather unavailable today" in tips[0]


def test_parse_precaution_badge_extracts_label_and_time_range() -> None:
    badge = parse_precaution_badge(
        "Sun / UV: Peak UV (7.8) is between 11:00 AM - 2:00 PM — use SPF 30+ sunscreen."
    )
    assert badge["label"] == "Sun / UV"
    assert badge["time_range"] == "11:00 AM - 2:00 PM"
    assert "SPF 30+" in badge["detail"]

    normal = parse_precaution_badge("No special precautions needed.")
    assert normal["label"] == "All clear"
    assert normal["time_range"] == "All day"
