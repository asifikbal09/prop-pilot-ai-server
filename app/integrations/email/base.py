from typing import Protocol


class EmailSender(Protocol):
    """Contract for sending transactional and follow-up emails."""

    async def send(self, to_email: str, subject: str, body: str) -> None: ...
