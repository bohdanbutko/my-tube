from uuid import UUID, uuid7

import pytest
from in_memory import FakeAuthorEmails, InMemoryDatabase, InMemoryUnitOfWork, RecordingMailer

from notification.application.notifications import Notifications

LINK = "http://localhost:5173/reset-password?token=the-secret"


@pytest.fixture
def mailer() -> RecordingMailer:
    return RecordingMailer()


@pytest.fixture
def notifications(mailer: RecordingMailer) -> Notifications:
    database = InMemoryDatabase()
    return Notifications(lambda: InMemoryUnitOfWork(database), mailer, FakeAuthorEmails())


async def test_the_link_is_emailed_to_the_address_the_event_carries(notifications: Notifications, mailer):
    await notifications.password_reset_requested(uuid7(), "ada@example.com", LINK)

    [mail] = mailer.sent
    assert mail.to == "ada@example.com"
    assert "password" in mail.subject.lower()
    assert LINK in mail.body
    assert "did not ask" in mail.body  # what to do when it was not the user


async def test_the_same_event_delivered_again_sends_no_second_email(notifications: Notifications, mailer):
    event_id = uuid7()

    await notifications.password_reset_requested(event_id, "ada@example.com", LINK)
    await notifications.password_reset_requested(event_id, "ada@example.com", LINK)

    assert len(mailer.sent) == 1


async def test_two_requests_are_two_emails(notifications: Notifications, mailer):
    await notifications.password_reset_requested(uuid7(), "ada@example.com", LINK)
    await notifications.password_reset_requested(uuid7(), "ada@example.com", LINK + "2")

    assert len(mailer.sent) == 2


async def test_when_the_mail_server_is_down_nothing_is_marked_sent_and_the_next_delivery_sends_it(
    notifications: Notifications, mailer
):
    event_id = UUID(int=7)
    mailer.down = True

    with pytest.raises(ConnectionError):
        await notifications.password_reset_requested(event_id, "ada@example.com", LINK)
    mailer.down = False
    await notifications.password_reset_requested(event_id, "ada@example.com", LINK)

    assert len(mailer.sent) == 1
