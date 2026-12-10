from typing import Annotated

from fastapi import Depends

from app.core.config import get_settings
from app.integrations.email.base import EmailSender
from app.integrations.email.smtp import SMTPEmailSender


def get_email_sender() -> EmailSender:
    return SMTPEmailSender(get_settings())


EmailSenderDep = Annotated[EmailSender, Depends(get_email_sender)]
