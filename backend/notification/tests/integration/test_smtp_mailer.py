import pytest
from conftest import Mailpit

from notification.adapters.outbound.smtp.mailer import SmtpMailer

pytestmark = pytest.mark.integration


async def test_an_email_reaches_the_mail_server_with_its_sender_subject_and_text(mailpit: Mailpit):
    mailer = SmtpMailer(mailpit.host, mailpit.smtp_port, "my-tube <noreply@my-tube.local>")

    await mailer.send("author@example.com", "Your video is ready", "It is in the feed now.")

    [message] = mailpit.messages()
    assert message["To"][0]["Address"] == "author@example.com"
    assert message["From"]["Address"] == "noreply@my-tube.local"
    assert message["Subject"] == "Your video is ready"
    assert "It is in the feed now." in mailpit.text_of(message)
