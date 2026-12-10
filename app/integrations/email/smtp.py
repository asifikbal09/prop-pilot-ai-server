import logging
from email.message import EmailMessage

import aiosmtplib

from app.core.config import Settings

logger = logging.getLogger("uvicorn.error")


class SMTPEmailSender:
    """Async SMTP email sender with a safe dry-run mode when SMTP_ENABLED is False."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def send(self, to_email: str, subject: str, body: str) -> None:
        if not self.settings.SMTP_ENABLED:
            logger.info(
                "[email dry-run] to=%s subject=%r body_len=%d",
                to_email,
                subject,
                len(body),
            )
            return

        msg = EmailMessage()
        msg["From"] = self.settings.SMTP_FROM_EMAIL
        msg["To"] = to_email
        msg["Subject"] = subject
        msg.set_content(body)

        await aiosmtplib.send(
            msg,
            hostname=self.settings.SMTP_HOST,
            port=self.settings.SMTP_PORT,
            username=self.settings.SMTP_USER or None,
            password=self.settings.SMTP_PASSWORD.get_secret_value() or None,
            start_tls=self.settings.SMTP_USE_TLS,
            timeout=15,
        )
