import pytest
from pydantic import ValidationError

from notification.adapters.outbound.smtp import mailer as mailer_module
from notification.adapters.outbound.smtp.mailer import SmtpMailer
from notification.settings import ConsumerSettings

REQUIRED = {
    "DATABASE_URL": "postgresql+psycopg://u:p@db/n",
    "KAFKA_BOOTSTRAP_SERVERS": "kafka:9092",
    "SCHEMA_REGISTRY_URL": "http://registry:8081",
    "SMTP_HOST": "mail.example.com",
    "AUTH_URL": "http://auth:8000",
    "AUTH_CLIENT_SECRET": "secret",
}


def settings_with(monkeypatch: pytest.MonkeyPatch, **variables: str) -> ConsumerSettings:
    for name, value in {**REQUIRED, **variables}.items():
        monkeypatch.setenv(f"NOTIFICATION_{name}", value)
    return ConsumerSettings()


@pytest.fixture
def sent(monkeypatch: pytest.MonkeyPatch) -> list[dict]:
    calls: list[dict] = []

    async def send(message, **options):
        calls.append(options)

    monkeypatch.setattr(mailer_module.aiosmtplib, "send", send)
    return calls


@pytest.mark.parametrize(
    ("security", "expected"),
    [
        ("none", {"start_tls": False, "use_tls": False}),
        ("starttls", {"start_tls": True, "use_tls": False}),
        ("tls", {"start_tls": False, "use_tls": True}),
    ],
)
async def test_the_mail_server_is_spoken_to_with_the_security_it_is_set_for(sent, security, expected):
    mailer = SmtpMailer("mail.example.com", 587, "me <me@example.com>", security=security)

    await mailer.send("a@example.com", "Subject", "Body")

    assert {name: sent[0][name] for name in expected} == expected


async def test_the_login_is_sent_to_the_mail_server_only_when_it_is_set(sent):
    plain = SmtpMailer("mail.example.com", 587, "me <me@example.com>")
    logging_in = SmtpMailer(
        "mail.example.com", 587, "me <me@example.com>", security="starttls", username="user", password="pw"
    )

    await plain.send("a@example.com", "Subject", "Body")
    await logging_in.send("a@example.com", "Subject", "Body")

    assert (sent[0]["username"], sent[0]["password"]) == (None, None)
    assert (sent[1]["username"], sent[1]["password"]) == ("user", "pw")


def test_the_mail_server_is_not_secured_and_has_no_login_unless_set(monkeypatch: pytest.MonkeyPatch):
    settings = settings_with(monkeypatch)

    assert (settings.smtp_security, settings.smtp_username, settings.smtp_password) == ("none", None, None)


def test_a_login_with_a_security_is_taken(monkeypatch: pytest.MonkeyPatch):
    settings = settings_with(monkeypatch, SMTP_SECURITY="starttls", SMTP_USERNAME="user", SMTP_PASSWORD="pw")

    assert settings.smtp_password is not None and settings.smtp_password.get_secret_value() == "pw"


@pytest.mark.parametrize(
    "options",
    [
        {"SMTP_USERNAME": "user", "SMTP_PASSWORD": "pw"},
        {"SMTP_SECURITY": "starttls", "SMTP_USERNAME": "user"},
        {"SMTP_SECURITY": "starttls", "SMTP_PASSWORD": "pw"},
        {"SMTP_SECURITY": "ssl"},
    ],
    ids=["a-password-in-the-clear", "no-password", "no-user", "unknown-security"],
)
def test_a_login_that_would_go_in_the_clear_or_is_half_set_stops_the_start(
    monkeypatch: pytest.MonkeyPatch, options: dict[str, str]
):
    with pytest.raises(ValidationError):
        settings_with(monkeypatch, **options)
