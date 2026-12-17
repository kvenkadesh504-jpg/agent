"""Entry point for the headless Morning Weather & News Email Agent."""

import logging

from config import (
    configure_logging,
    get_ist_now,
    get_location,
    load_config,
    parse_optional_float,
    parse_recipients,
    parse_smtp_port,
)
from email_builder import build_html, build_plain_text, build_subject
from mailer import send_email
from news import fetch_all_news, fetch_news_section
from precautions import generate_precautions, parse_precaution_badge
from weather import _fetch_json, fetch_weather

__all__ = [
    "_fetch_json",
    "build_html",
    "build_plain_text",
    "build_subject",
    "configure_logging",
    "fetch_all_news",
    "fetch_news_section",
    "fetch_weather",
    "generate_precautions",
    "get_ist_now",
    "get_location",
    "load_config",
    "main",
    "parse_optional_float",
    "parse_precaution_badge",
    "parse_recipients",
    "parse_smtp_port",
    "send_email",
]

logger = logging.getLogger("morning_brief")


def main() -> int:
    """Run the headless Morning Weather & News Email Agent."""
    configure_logging()
    try:
        cfg = load_config()
        location = get_location(cfg)
        now_ist = get_ist_now()

        logger.info("Fetching weather for %s...", location["name"])
        try:
            weather_data = fetch_weather(location["lat"], location["lon"])
        except Exception as exc:
            logger.warning(
                "Weather fetch failed (%s). Continuing with 'Weather unavailable today'.",
                exc,
            )
            weather_data = None

        tips = generate_precautions(weather_data)

        logger.info("Fetching International and India news feeds...")
        news_data = fetch_all_news()

        subject = build_subject(location["name"], now_ist)
        plain_body = build_plain_text(location, weather_data, tips, news_data, now_ist)
        html_body = build_html(location, weather_data, tips, news_data, now_ist)

        logger.info("Sending email (%s)...", subject)
        send_email(cfg, subject, plain_body, html_body)
        recipients = parse_recipients(cfg["email_to"])
        logger.info("Morning brief sent successfully to %d recipient(s).", len(recipients))
        return 0
    except Exception as exc:
        logger.error("Morning brief failed: %s", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
