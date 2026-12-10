"""Outbound email helper for parent password resets (Resend HTTP API or SMTP). Never logs addresses or tokens."""
from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

import httpx

from aegis.settings import get_settings

log = logging.getLogger("aegis.email")


def is_configured() -> bool:
    s = get_settings()
    return bool(s.resend_api_key or s.smtp_host)


def send_password_reset(to_email: str, reset_url: str) -> bool:
    s = get_settings()
    body = (
        "You requested a password reset for your AEGIS-Browse parent account.\n\n"
        f"Open this link within 30 minutes to set a new password:\n{reset_url}\n\n"
        "If you did not request this, you can safely ignore this message.\n"
    )
    if s.resend_api_key:
        try:
            r = httpx.post(
                "https://api.resend.com/emails",
                headers={"Authorization": f"Bearer {s.resend_api_key}"},
                json={
                    "from": s.email_from,
                    "to": [to_email],
                    "subject": "AEGIS-Browse password reset",
                    "text": body,
                },
                timeout=10,
            )
            if r.status_code >= 300:
                log.warning("resend email failed with status %d", r.status_code)
                return False
            return True
        except httpx.HTTPError as e:
            log.warning("resend email failed: %s", type(e).__name__)
            return False

    if s.smtp_host:
        msg = EmailMessage()
        msg["Subject"] = "AEGIS-Browse password reset"
        msg["From"] = s.email_from
        msg["To"] = to_email
        msg.set_content(body)
        try:
            with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=10) as srv:
                srv.starttls()
                if s.smtp_user:
                    srv.login(s.smtp_user, s.smtp_password)
                srv.send_message(msg)
            return True
        except (OSError, smtplib.SMTPException) as e:
            log.warning("smtp email failed: %s", type(e).__name__)
            return False

    return False
