"""Unit tests for config, mailer 3x retries, weather fallback, and logging safety."""

import logging
import os
import smtplib
from unittest.mock import patch

import pytest

import config
import mailer
import weather_agent


def test_get_location_requires_env_vars() -> None:
    with pytest.raises(ValueError) as exc_info:
        config.get_location({"location_name": "", "home_lat": None, "home_lon": None})
    msg = str(exc_info.value)
    assert "LOCATION_NAME" in msg
    assert "HOME_LAT" in msg
    assert "HOME_LON" in msg


def test_load_config_without_dotenv_module() -> None:
    env_patch = {
        "SMTP_HOST": "",
        "SMTP_PORT": "",
        "SMTP_USER": "me@gmail.com",
        "SMTP_PASSWORD": "secret",
        "EMAIL_TO": "me@gmail.com",
        "LOCATION_NAME": "Coimbatore",
        "HOME_LAT": "11.0168",
        "HOME_LON": "76.9558",
    }
    with patch.object(config, "load_dotenv", None), patch.dict(os.environ, env_patch, clear=False):
        cfg = config.load_config()
    assert cfg["smtp_host"] == "smtp.gmail.com"
    assert cfg["smtp_port"] == 587
    assert cfg["location_name"] == "Coimbatore"


def test_mailer_retries_three_times_with_backoff() -> None:
    cfg = {
        "smtp_host": "smtp.gmail.com",
        "smtp_port": 587,
        "smtp_user": "sender@gmail.com",
        "smtp_password": "abcd efgh ijkl mnop",
        "email_to": "a@example.com",
    }
    with patch(
        "mailer._send_once",
        side_effect=[RuntimeError("err1"), RuntimeError("err2"), None],
    ) as mock_send, patch("mailer.time.sleep") as mock_sleep:
        mailer.send_email(cfg, "Subject", "Plain", "<p>HTML</p>", backoff_seconds=1.0)

    assert mock_send.call_count == 3
    assert [call.args[0] for call in mock_sleep.call_args_list] == [1.0, 2.0]


def test_mailer_does_not_retry_auth_failure() -> None:
    cfg = {
        "smtp_host": "smtp.gmail.com",
        "smtp_port": 587,
        "smtp_user": "sender@gmail.com",
        "smtp_password": "wrong password",
        "email_to": "a@example.com",
    }
    with patch(
        "mailer._send_once",
        side_effect=smtplib.SMTPAuthenticationError(535, b"Bad credentials"),
    ) as mock_send, patch("mailer.time.sleep") as mock_sleep:
        with pytest.raises(RuntimeError, match="SMTP authentication failed"):
            mailer.send_email(cfg, "Subject", "Plain", "<p>HTML</p>")

    assert mock_send.call_count == 1
    assert mock_sleep.call_count == 0


def test_main_sends_email_even_when_weather_fails_and_hides_secrets(
    caplog: pytest.LogCaptureFixture,
) -> None:
    env_patch = {
        "SMTP_HOST": "smtp.gmail.com",
        "SMTP_PORT": "587",
        "SMTP_USER": "sender@gmail.com",
        "SMTP_PASSWORD": "abcd efgh ijkl mnop",
        "EMAIL_TO": "a@example.com, b@example.com",
        "LOCATION_NAME": "Coimbatore",
        "HOME_LAT": "11.0168",
        "HOME_LON": "76.9558",
    }
    sent_payloads: list[tuple[str, str, str]] = []

    def fake_send(_cfg: dict, subject: str, plain: str, html_body: str) -> None:
        sent_payloads.append((subject, plain, html_body))

    caplog.set_level(logging.INFO)
    with patch.dict(os.environ, env_patch, clear=False), patch(
        "weather_agent.fetch_weather", side_effect=RuntimeError("Open-Meteo down")
    ), patch(
        "weather_agent.fetch_all_news",
        return_value={"international": [], "india": []},
    ), patch("weather_agent.send_email", side_effect=fake_send):
        rc = weather_agent.main()

    assert rc == 0
    assert len(sent_payloads) == 1
    _subj, plain, html_body = sent_payloads[0]
    assert "Weather unavailable today" in plain
    assert "Weather unavailable today" in html_body
    assert "abcd" not in caplog.text
    assert "abcdefghijklmnop" not in caplog.text


def test_main_returns_nonzero_on_missing_location() -> None:
    with patch.dict(
        os.environ,
        {"LOCATION_NAME": "", "HOME_LAT": "", "HOME_LON": ""},
        clear=False,
    ):
        assert weather_agent.main() == 1
