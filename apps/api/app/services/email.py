from __future__ import annotations

import sys
from email.message import EmailMessage
from typing import Protocol

import aiosmtplib
import httpx

from app.core.config import Settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class EmailSender(Protocol):
    """Protocol for transactional email delivery providers."""

    async def send_password_reset(
        self,
        *,
        to_email: str,
        recipient_name: str,
        reset_url: str,
        ttl_minutes: int,
    ) -> None:
        """Send a password reset email containing a single-use reset link."""
        ...


class ConsoleEmailSender:
    """Development email sender that writes a preview without storing tokens in structured logs."""

    def __init__(self, *, is_development: bool) -> None:
        self._is_development = is_development

    async def send_password_reset(
        self,
        *,
        to_email: str,
        recipient_name: str,
        reset_url: str,
        ttl_minutes: int,
    ) -> None:
        logger.info(
            "password_reset_email_dispatched",
            backend="console",
            recipient_domain=to_email.split("@")[-1],
        )
        if self._is_development:
            sys.stderr.write(
                f"\n[Groundwork Dev Email] Password reset for {recipient_name} <{to_email}> "
                f"(valid {ttl_minutes}m): {reset_url}\n"
            )
            sys.stderr.flush()


class SmtpEmailSender:
    """SMTP email sender compatible with Mailpit in dev and production SMTP relays."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def send_password_reset(
        self,
        *,
        to_email: str,
        recipient_name: str,
        reset_url: str,
        ttl_minutes: int,
    ) -> None:
        msg = EmailMessage()
        msg["From"] = self._settings.email_from
        msg["To"] = to_email
        msg["Subject"] = "Reset your Groundwork password"
        msg.set_content(
            f"Hi {recipient_name},\n\n"
            "We received a request to reset your Groundwork password.\n"
            f"Use this link within {ttl_minutes} minutes:\n\n"
            f"{reset_url}\n\n"
            "If you did not request this, you can safely ignore this message.\n"
        )

        await aiosmtplib.send(
            msg,
            hostname=self._settings.smtp_host,
            port=self._settings.smtp_port,
            username=self._settings.smtp_user,
            password=self._settings.smtp_password,
            start_tls=self._settings.smtp_use_tls,
            timeout=10.0,
        )
        logger.info(
            "password_reset_email_dispatched",
            backend="smtp",
            recipient_domain=to_email.split("@")[-1],
        )


class ResendEmailSender:
    """Resend HTTPS API email sender for production delivery."""

    def __init__(self, *, api_key: str, email_from: str) -> None:
        self._api_key = api_key
        self._email_from = email_from

    async def send_password_reset(
        self,
        *,
        to_email: str,
        recipient_name: str,
        reset_url: str,
        ttl_minutes: int,
    ) -> None:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                "https://api.resend.com/emails",
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={
                    "from": self._email_from,
                    "to": [to_email],
                    "subject": "Reset your Groundwork password",
                    "text": (
                        f"Hi {recipient_name},\n\n"
                        f"Use this link within {ttl_minutes} minutes to reset your password:\n"
                        f"{reset_url}\n\n"
                        "If you did not request a reset, you can ignore this email.\n"
                    ),
                },
            )
            response.raise_for_status()
        logger.info(
            "password_reset_email_dispatched",
            backend="resend",
            recipient_domain=to_email.split("@")[-1],
        )


def build_email_sender(settings: Settings) -> EmailSender:
    """Instantiate the configured EmailSender backend."""
    if settings.email_backend == "smtp":
        return SmtpEmailSender(settings)
    if settings.email_backend == "resend":
        if not settings.resend_api_key:
            raise ValueError("RESEND_API_KEY must be set when EMAIL_BACKEND=resend")
        return ResendEmailSender(
            api_key=settings.resend_api_key,
            email_from=settings.email_from,
        )
    return ConsoleEmailSender(is_development=settings.app_env == "development")
