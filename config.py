"""Configuration, timezone, HTTP defaults, and logging setup."""

import logging
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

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

PLACEHOLDER_VALUES = {
    "your.email@gmail.com",
    "your_16_char_gmail_app_password",
}


def configure_logging(level: int = logging.INFO) -> logging.Logger:
    """Configure application-wide logging without exposing secrets."""
    root = logging.getLogger()
    if not root.handlers:
        logging.basicConfig(
            level=level,
            format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
    else:
        root.setLevel(level)
    return logging.getLogger("morning_brief")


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


def parse_recipients(email_to: str) -> List[str]:
    """Split a comma-separated recipient string into clean email addresses."""
    return [addr.strip() for addr in email_to.split(",") if addr.strip()]


def load_config(env_path: Optional[Path] = None) -> Dict[str, Any]:
    """Load configuration from environment variables and an optional .env file."""
    target_env = env_path or (Path(__file__).resolve().parent / ".env")
    if load_dotenv is not None and target_env.exists():
        load_dotenv(dotenv_path=target_env)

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
    """Validate and return location metadata from LOCATION_NAME, HOME_LAT, HOME_LON."""
    missing: List[str] = []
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
