"""Shared helpers, .env persistence, styling, scheduler, and cached loaders."""

import importlib
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import streamlit as st
from dotenv import dotenv_values, set_key

import weather_agent

APP_DIR = Path(__file__).resolve().parent
ENV_PATH = APP_DIR / ".env"
ENV_EXAMPLE_PATH = APP_DIR / ".env.example"
AGENT_SCRIPT_PATH = APP_DIR / "weather_agent.py"
TASK_NAME = "MorningWeatherNewsAgent"
CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
_AGENT_MTIME_NS: Optional[int] = None


def _get_agent_mtime_ns() -> int:
    """Return weather_agent.py mtime in nanoseconds for cache invalidation."""
    try:
        return AGENT_SCRIPT_PATH.stat().st_mtime_ns
    except OSError:
        return 0


def _ensure_fresh_agent_module() -> None:
    """Reload weather_agent in memory if weather_agent.py was edited on disk."""
    global _AGENT_MTIME_NS
    current_mtime = _get_agent_mtime_ns()
    if _AGENT_MTIME_NS is None:
        _AGENT_MTIME_NS = current_mtime
        return
    if current_mtime != _AGENT_MTIME_NS:
        importlib.reload(weather_agent)
        _AGENT_MTIME_NS = current_mtime

OPEN_METEO_GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
NOMINATIM_REVERSE_URL = "https://nominatim.openstreetmap.org/reverse"

ENV_FIELDS = [
    "SMTP_HOST",
    "SMTP_PORT",
    "SMTP_USER",
    "SMTP_PASSWORD",
    "EMAIL_TO",
    "LOCATION_NAME",
    "HOME_LAT",
    "HOME_LON",
]
PLACEHOLDER_VALUES = {
    "your.email@gmail.com",
    "your_16_char_gmail_app_password",
}


def apply_modern_style() -> None:
    """Apply theme-aware styling (#774D78, #AF8EB1, #B7D0CC, #F1E3C4) for light and dark modes."""
    try:
        theme_type = st.context.theme.type
    except Exception:
        theme_type = None

    light_rules = """
        .stApp {
            background:
                radial-gradient(900px 500px at 85% -10%, rgba(183,208,204,0.35), transparent 60%),
                radial-gradient(700px 420px at 0% 100%, rgba(175,142,177,0.20), transparent 60%),
                #FAF5EA;
        }
        [data-testid="stSidebar"] {
            background: #F1E3C4;
            border-right: 1px solid #D8C8A8;
        }
        [data-testid="stForm"],
        div[data-testid="stVerticalBlockBorderWrapper"],
        [data-testid="stMetric"] {
            background: rgba(255, 255, 255, 0.94);
            border: 1px solid #B7D0CC;
            border-radius: 16px;
            box-shadow: 0 4px 20px rgba(119, 77, 120, 0.08);
        }
        .stTextInput input, .stNumberInput input {
            background: #FFFFFF !important;
            border: 1px solid #B7D0CC !important;
            border-radius: 10px !important;
            color: #2B1D2C !important;
        }
        .stTextInput input:focus, .stNumberInput input:focus {
            border-color: #774D78 !important;
            box-shadow: 0 0 0 3px rgba(175,142,177,0.30) !important;
        }
        .stButton > button[kind="primary"], .stFormSubmitButton > button {
            background: linear-gradient(135deg, #774D78, #5E3B5F);
            border: none;
            border-radius: 10px;
            color: #fff;
            font-weight: 600;
        }
        .stButton > button[kind="primary"]:hover, .stFormSubmitButton > button:hover {
            filter: brightness(1.08);
        }
        .stButton > button[kind="secondary"] {
            background: #FFFFFF;
            border: 1px solid #B7D0CC;
            border-radius: 10px;
            color: #2B1D2C;
        }
        [data-testid="stSidebarNav"] a[aria-current="page"] {
            background: rgba(119,77,120,0.14);
            border-radius: 10px;
        }
    """

    dark_rules = """
        .stApp {
            background:
                radial-gradient(900px 520px at 88% -8%, rgba(175,142,177,0.22), transparent 60%),
                radial-gradient(760px 440px at 0% 100%, rgba(183,208,204,0.14), transparent 62%),
                #1B131C;
        }
        [data-testid="stSidebar"] {
            background: linear-gradient(180deg, #231725 0%, #2D1F30 100%);
            border-right: 1px solid #5B3C5C;
        }
        [data-testid="stForm"],
        div[data-testid="stVerticalBlockBorderWrapper"],
        [data-testid="stMetric"] {
            background: rgba(38, 28, 40, 0.90);
            border: 1px solid #5B3C5C;
            border-radius: 16px;
            box-shadow: 0 8px 30px rgba(14, 9, 15, 0.45);
        }
        .stTextInput input, .stNumberInput input {
            background: #2D2130 !important;
            border: 1px solid #684769 !important;
            border-radius: 10px !important;
            color: #F5EFF6 !important;
        }
        .stTextInput input:focus, .stNumberInput input:focus {
            border-color: #B7D0CC !important;
            box-shadow: 0 0 0 3px rgba(183,208,204,0.24) !important;
        }
        .stButton > button[kind="primary"], .stFormSubmitButton > button {
            background: linear-gradient(135deg, #774D78, #8F5E91);
            border: none;
            border-radius: 10px;
            color: #fff;
            font-weight: 600;
        }
        .stButton > button[kind="primary"]:hover, .stFormSubmitButton > button:hover {
            filter: brightness(1.1);
        }
        .stButton > button[kind="secondary"] {
            background: rgba(119, 77, 120, 0.22);
            border: 1px solid #5B3C5C;
            border-radius: 10px;
            color: #F5EFF6;
        }
        [data-testid="stSidebarNav"] a[aria-current="page"] {
            background: rgba(175,142,177,0.22);
            border-radius: 10px;
        }
    """

    if theme_type == "dark":
        css = f"<style>{dark_rules}</style>"
    elif theme_type == "light":
        css = f"<style>{light_rules}</style>"
    else:
        css = f"<style>{light_rules}\n@media (prefers-color-scheme: dark) {{\n{dark_rules}\n}}</style>"

    st.html(css)


def is_smtp_configured(values: Dict[str, str]) -> bool:
    """Return True when sender Gmail, App Password, and recipient are non-placeholder."""
    for key in ("SMTP_USER", "SMTP_PASSWORD", "EMAIL_TO"):
        val = (values.get(key) or "").strip()
        if not val or val in PLACEHOLDER_VALUES:
            return False
    return True


def ensure_env_file(
    env_path: Path = ENV_PATH, example_path: Path = ENV_EXAMPLE_PATH
) -> None:
    """Create .env from .env.example if it does not exist yet."""
    if env_path.exists():
        return
    if example_path.exists():
        shutil.copyfile(example_path, env_path)
    else:
        env_path.write_text("", encoding="utf-8")


def load_env_dict(env_path: Path = ENV_PATH) -> Dict[str, str]:
    """Load current .env key-value pairs with safe string defaults."""
    ensure_env_file(env_path)
    raw = dotenv_values(env_path)
    return {key: (raw.get(key) or "").strip() for key in ENV_FIELDS}


def save_env_dict(values: Dict[str, str], env_path: Path = ENV_PATH) -> None:
    """Persist settings into .env while preserving file structure."""
    ensure_env_file(env_path)
    for key in ENV_FIELDS:
        val = (values.get(key) or "").strip()
        if (
            key == "SMTP_PASSWORD"
            and (values.get("SMTP_HOST") or "").strip().lower() == "smtp.gmail.com"
        ):
            val = val.replace(" ", "")
        set_key(str(env_path), key, val, quote_mode="never")


def values_to_agent_config(values: Dict[str, str]) -> Dict[str, Any]:
    """Convert form strings into the config dict expected by weather_agent."""
    smtp_user = (values.get("SMTP_USER") or "").strip()
    if smtp_user and (" " in smtp_user or "@" not in smtp_user):
        raise ValueError(
            f"Invalid Sender Gmail address ({smtp_user!r}): remove spaces and include '@'."
        )

    email_to = (values.get("EMAIL_TO") or "").strip()
    for addr in weather_agent.parse_recipients(email_to):
        if " " in addr or "@" not in addr:
            raise ValueError(
                f"Invalid recipient email address ({addr!r}): remove spaces and include '@'."
            )

    return {
        "smtp_host": (values.get("SMTP_HOST") or "smtp.gmail.com").strip(),
        "smtp_port": weather_agent.parse_smtp_port(values.get("SMTP_PORT")),
        "smtp_user": smtp_user,
        "smtp_password": (values.get("SMTP_PASSWORD") or "").strip(),
        "email_to": email_to,
        "location_name": (values.get("LOCATION_NAME") or "").strip(),
        "home_lat": weather_agent.parse_optional_float(
            values.get("HOME_LAT"), "HOME_LAT"
        ),
        "home_lon": weather_agent.parse_optional_float(
            values.get("HOME_LON"), "HOME_LON"
        ),
    }


def get_form_values() -> Dict[str, str]:
    """Load .env values with placeholder SMTP defaults cleared for clean form editing."""
    raw = load_env_dict()
    return {
        key: ("" if val in PLACEHOLDER_VALUES else val) for key, val in raw.items()
    }


def reverse_geocode_city(lat: float, lon: float) -> str:
    """Resolve a city/town name for coordinates using Nominatim."""
    try:
        data = weather_agent._fetch_json(
            NOMINATIM_REVERSE_URL,
            {"format": "jsonv2", "lat": lat, "lon": lon, "zoom": 10},
            "Nominatim",
            retries=1,
        )
        addr = data.get("address") or {}
        for key in (
            "city",
            "town",
            "village",
            "suburb",
            "state_district",
            "county",
            "state",
        ):
            if addr.get(key):
                return str(addr[key])
    except Exception:
        pass
    return f"{lat:.4f}, {lon:.4f}"


@st.cache_data(ttl="1h", show_spinner=False)
def search_cities(query: str, limit: int = 5) -> List[Dict[str, Any]]:
    """Search city/town coordinates via Open-Meteo Geocoding API (cached 1 hour)."""
    cleaned = query.strip()
    if len(cleaned) < 2:
        return []
    data = weather_agent._fetch_json(
        OPEN_METEO_GEOCODING_URL,
        {"name": cleaned, "count": limit, "language": "en", "format": "json"},
        "Open-Meteo Geocoding",
        retries=2,
    )
    results = data.get("results") or []
    formatted: List[Dict[str, Any]] = []
    for item in results:
        parts = [item.get("name", "")]
        if item.get("admin1"):
            parts.append(str(item["admin1"]))
        if item.get("country"):
            parts.append(str(item["country"]))
        formatted.append(
            {
                "name": str(item.get("name", cleaned)),
                "label": ", ".join(p for p in parts if p),
                "lat": float(item["latitude"]),
                "lon": float(item["longitude"]),
            }
        )
    return formatted


def save_pinned_location(name: str, lat: float, lon: float) -> None:
    """Persist LOCATION_NAME, HOME_LAT, and HOME_LON to .env and clear cache."""
    values = load_env_dict()
    values["LOCATION_NAME"] = name.strip()
    values["HOME_LAT"] = f"{lat:.4f}"
    values["HOME_LON"] = f"{lon:.4f}"
    save_env_dict(values)
    clear_brief_cache()


def _config_cache_key(values: Dict[str, str]) -> Tuple[Any, ...]:
    """Build a hashable cache key from location fields and script mtime."""
    return (
        *(
            (k, values.get(k, ""))
            for k in ("LOCATION_NAME", "HOME_LAT", "HOME_LON")
        ),
        ("AGENT_MTIME_NS", _get_agent_mtime_ns()),
    )


@st.cache_data(ttl="10m", show_spinner=False)
def _load_brief_cached(cache_key: Tuple[Any, ...]) -> Dict[str, Any]:
    """Fetch weather, precautions, and RSS news (cached 10 minutes)."""
    _ensure_fresh_agent_module()
    values = {k: v for k, v in cache_key if k != "AGENT_MTIME_NS"}
    config = values_to_agent_config(values)
    location = weather_agent.get_location(config)
    now_ist = weather_agent.get_ist_now()
    weather = weather_agent.fetch_weather(location["lat"], location["lon"])
    precautions = weather_agent.generate_precautions(weather)
    news = weather_agent.fetch_all_news()
    subject = weather_agent.build_subject(location["name"], now_ist)
    plain_body = weather_agent.build_plain_text(
        location, weather, precautions, news, now_ist
    )
    html_body = weather_agent.build_html(
        location, weather, precautions, news, now_ist
    )
    return {
        "location": location,
        "weather": weather,
        "precautions": precautions,
        "news": news,
        "now_ist": now_ist,
        "subject": subject,
        "plain_body": plain_body,
        "html_body": html_body,
    }


def load_brief() -> Dict[str, Any]:
    """Load the morning brief using current .env values and cache."""
    values = load_env_dict()
    return _load_brief_cached(_config_cache_key(values))


def clear_brief_cache() -> None:
    """Reload weather_agent if changed and clear cached brief data for a fresh fetch."""
    _ensure_fresh_agent_module()
    _load_brief_cached.clear()


def send_current_brief() -> Tuple[str, str]:
    """Send the brief via SMTP using current .env settings; return (recipients, subject)."""
    values = load_env_dict()
    config = values_to_agent_config(values)
    brief = load_brief()
    weather_agent.send_email(
        config,
        brief["subject"],
        brief["plain_body"],
        brief["html_body"],
    )
    recipients = ", ".join(weather_agent.parse_recipients(config["email_to"]))
    return recipients, brief["subject"]


def validate_schedule_time(schedule_time: str) -> str:
    """Validate and normalize a 24-hour HH:MM schedule string."""
    cleaned = schedule_time.strip()
    parts = cleaned.split(":")
    if len(parts) != 2:
        raise ValueError("Schedule time must be in HH:MM 24-hour format (e.g., 06:30).")
    try:
        hour = int(parts[0])
        minute = int(parts[1])
    except ValueError as exc:
        raise ValueError("Schedule time must contain valid numbers (HH:MM).") from exc
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError("Schedule time must be between 00:00 and 23:59.")
    return f"{hour:02d}:{minute:02d}"


def resolve_background_python() -> str:
    """Return pythonw.exe if available next to the active interpreter."""
    exe = Path(sys.executable)
    pythonw = exe.with_name("pythonw.exe")
    if sys.platform == "win32" and pythonw.exists():
        return str(pythonw)
    return str(exe)


def build_schtasks_create_args(
    python_exe: Optional[str] = None,
    script_path: Path = AGENT_SCRIPT_PATH,
    task_name: str = TASK_NAME,
    schedule_time: str = "06:30",
    days: Optional[List[str]] = None,
) -> List[str]:
    """Build schtasks /Create command arguments for a user-chosen time and cadence."""
    normalized_time = validate_schedule_time(schedule_time)
    py_path = python_exe or resolve_background_python()
    task_run = f'"{py_path}" "{script_path}"'
    args = ["schtasks", "/Create", "/TN", task_name, "/TR", task_run]
    if days and len(days) < 7:
        valid_days = [d.strip().upper() for d in days if d.strip()]
        if not valid_days:
            raise ValueError("Select at least one day for a weekly schedule.")
        args.extend(["/SC", "WEEKLY", "/D", ",".join(valid_days)])
    else:
        args.extend(["/SC", "DAILY"])
    args.extend(["/ST", normalized_time, "/F"])
    return args


def query_schedule_status(task_name: str = TASK_NAME) -> str:
    """Check whether the Windows Task Scheduler job is registered and read its timing."""
    if sys.platform != "win32":
        return "Windows Task Scheduler only"
    try:
        proc = subprocess.run(
            ["schtasks", "/Query", "/TN", task_name, "/FO", "LIST", "/V"],
            capture_output=True,
            text=True,
            creationflags=CREATE_NO_WINDOW,
            timeout=10,
        )
        if proc.returncode != 0:
            return "Not scheduled"
        start_time = ""
        sched_type = ""
        for line in (proc.stdout or "").splitlines():
            if line.startswith("Start Time:"):
                start_time = line.split(":", 1)[1].strip()
            elif line.startswith("Schedule Type:"):
                sched_type = line.split(":", 1)[1].strip()
        if start_time and sched_type:
            return f"Scheduled ({sched_type} at {start_time})"
        if start_time:
            return f"Scheduled at {start_time}"
        return "Scheduled"
    except Exception:
        return "Schedule status unknown"


def register_daily_schedule(
    schedule_time: str = "06:30",
    days: Optional[List[str]] = None,
) -> str:
    """Register or update the Windows Task Scheduler job at the user's chosen time."""
    if sys.platform != "win32":
        raise RuntimeError("Windows Task Scheduler is only available on Windows.")
    cmd = build_schtasks_create_args(schedule_time=schedule_time, days=days)
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        creationflags=CREATE_NO_WINDOW,
        timeout=15,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "Unknown error").strip()
        raise RuntimeError(f"Task Scheduler failed: {detail}")
    return query_schedule_status()


def remove_daily_schedule() -> str:
    """Remove the Windows Task Scheduler job."""
    if sys.platform != "win32":
        raise RuntimeError("Windows Task Scheduler is only available on Windows.")
    proc = subprocess.run(
        ["schtasks", "/Delete", "/TN", TASK_NAME, "/F"],
        capture_output=True,
        text=True,
        creationflags=CREATE_NO_WINDOW,
        timeout=15,
    )
    if proc.returncode != 0 and "cannot find" not in (proc.stderr or "").lower():
        detail = (proc.stderr or proc.stdout or "Unknown error").strip()
        raise RuntimeError(f"Could not remove schedule: {detail}")
    return query_schedule_status()
