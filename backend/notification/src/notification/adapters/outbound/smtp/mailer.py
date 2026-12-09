from email.message import EmailMessage
from typing import Literal

import aiosmtplib

Security = Literal["none", "starttls", "tls"]


class SmtpMailer:
    """Sends a plain-text email through an SMTP server (Mailpit locally, which keeps what it gets and sends nothing).

    `security`: `starttls` (the usual port 587; the connection must become encrypted or the email is not sent) or `tls`
    (the connection is encrypted from the start, port 465).
    """

    def __init__(
        self,
        host: str,
        port: int,
        sender: str,
        *,
        security: Security = "none",
        username: str | None = None,
        password: str | None = None,
    ) -> None:
        self._host = host
        self._port = port
        self._sender = sender
        self._security = security
        self._username = username
        self._password = password

    async def send(self, to: str, subject: str, body: str) -> None:
        message = EmailMessage()
        message["From"] = self._sender
        message["To"] = to
        # A line break cannot be in a header. The title of a video is in the subject, and one that was accepted before
        # the rule of the upload may have a line break: it becomes a space and the email goes out.
        message["Subject"] = " ".join(subject.split())
        message.set_content(body)
        await aiosmtplib.send(
            message,
            hostname=self._host,
            port=self._port,
            timeout=10,
            start_tls=self._security == "starttls",
            use_tls=self._security == "tls",
            username=self._username,
            password=self._password,
        )
