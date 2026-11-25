from email.message import EmailMessage

import aiosmtplib


class SmtpMailer:
    """Sends a plain-text email through an SMTP server (Mailpit locally, which keeps what it gets and sends nothing)."""

    def __init__(self, host: str, port: int, sender: str) -> None:
        self._host = host
        self._port = port
        self._sender = sender

    async def send(self, to: str, subject: str, body: str) -> None:
        message = EmailMessage()
        message["From"] = self._sender
        message["To"] = to
        message["Subject"] = subject
        message.set_content(body)
        await aiosmtplib.send(message, hostname=self._host, port=self._port, timeout=10)
