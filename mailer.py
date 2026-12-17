"""SMTP mailer with STARTTLS/SSL support and 3-attempt exponential backoff retries."""

import logging
import smtplib
import ssl
import time
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any, Dict, List

from config import PLACEHOLDER_VALUES, SMTP_TIMEOUT_SECONDS, parse_recipients

logger = logging.getLogger(__name__)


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


def _send_once(
    smtp_host: str,
    smtp_port: int,
    smtp_user: str,
    smtp_password: str,
    recipients: List[str],
    message: MIMEMultipart,
    context: ssl.SSLContext,
) -> None:
    """Attempt one SMTP delivery (with port 587 -> SSL 465 fallback)."""
    try:
        _deliver_smtp(
            smtp_host, smtp_port, smtp_user, smtp_password, recipients, message, context
        )
    except smtplib.SMTPAuthenticationError as exc:
        raise smtplib.SMTPAuthenticationError(exc.smtp_code, exc.smtp_error) from exc
    except (smtplib.SMTPServerDisconnected, ssl.SSLError, OSError) as exc:
        if smtp_port == 587:
            try:
                _deliver_smtp(
                    smtp_host,
                    465,
                    smtp_user,
                    smtp_password,
                    recipients,
                    message,
                    context,
                )
                return
            except smtplib.SMTPAuthenticationError:
                raise
            except (smtplib.SMTPException, ssl.SSLError, OSError) as fallback_exc:
                raise RuntimeError(
                    f"SMTP failed on port 587 ({exc}) and fallback SSL port 465 ({fallback_exc})."
                ) from fallback_exc
        raise RuntimeError(f"Failed to send email via SMTP: {exc}") from exc
    except smtplib.SMTPException as exc:
        raise RuntimeError(f"Failed to send email via SMTP: {exc}") from exc


def send_email(
    config: Dict[str, Any],
    subject: str,
    plain_body: str,
    html_body: str,
    max_attempts: int = 3,
    backoff_seconds: float = 2.0,
) -> None:
    """Send multipart plain-text + HTML email via SMTP, retrying up to 3 times with backoff."""
    smtp_host = config["smtp_host"]
    smtp_port = config["smtp_port"]
    smtp_user = config["smtp_user"]
    smtp_password = config["smtp_password"]
    if smtp_host.lower() == "smtp.gmail.com":
        smtp_password = smtp_password.replace(" ", "")
    recipients = parse_recipients(config["email_to"])

    missing: List[str] = []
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
    last_exc: Optional[Exception] = None

    for attempt in range(1, max_attempts + 1):
        try:
            _send_once(
                smtp_host,
                smtp_port,
                smtp_user,
                smtp_password,
                recipients,
                message,
                context,
            )
            return
        except smtplib.SMTPAuthenticationError as exc:
            raise RuntimeError(
                "SMTP authentication failed. Verify SMTP_USER and SMTP_PASSWORD "
                "(for Gmail, use a 16-character App Password)."
            ) from exc
        except RuntimeError as exc:
            last_exc = exc
            if attempt < max_attempts:
                delay = backoff_seconds * (2 ** (attempt - 1))
                logger.warning(
                    "Email send attempt %d/%d failed (%s). Retrying in %.1fs...",
                    attempt,
                    max_attempts,
                    exc,
                    delay,
                )
                if delay > 0:
                    time.sleep(delay)

    raise RuntimeError(
        f"Email send failed after {max_attempts} attempts: {last_exc}"
    ) from last_exc
