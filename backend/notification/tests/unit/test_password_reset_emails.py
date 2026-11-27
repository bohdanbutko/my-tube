from uuid import UUID, uuid7

import pytest
from in_memory import FakeAuthorEmails, InMemoryDatabase, InMemoryUnitOfWork, RecordingMailer

from notification.application.notifications import Notifications

LINK = "http://localhost:5173/reset-password?token=the-secret"
ADA = UUID(int=1)


@pytest.fixture
def mailer() -> RecordingMailer:
    return RecordingMailer()


@pytest.fixture
def auth() -> FakeAuthorEmails:
    return FakeAuthorEmails({ADA: "ada@example.com"})


@pytest.fixture
def notifications(mailer: RecordingMailer, auth: FakeAuthorEmails) -> Notifications:
    database = InMemoryDatabase()
    return Notifications(lambda: InMemoryUnitOfWork(database), mailer, auth)


async def test_the_link_is_emailed_to_the_address_auth_has_of_the_user(notifications: Notifications, mailer):
    await notifications.password_reset_requested(uuid7(), ADA, LINK)

    [mail] = mailer.sent
    assert mail.to == "ada@example.com"
    assert "password" in mail.subject.lower()
    assert LINK in mail.body
    assert "did not ask" in mail.body  # what to do when it was not the user


async def test_the_same_event_delivered_again_sends_no_second_email(notifications: Notifications, mailer):
    event_id = uuid7()

    await notifications.password_reset_requested(event_id, ADA, LINK)
    await notifications.password_reset_requested(event_id, ADA, LINK)

    assert len(mailer.sent) == 1


async def test_two_requests_are_two_emails(notifications: Notifications, mailer):
    await notifications.password_reset_requested(uuid7(), ADA, LINK)
    await notifications.password_reset_requested(uuid7(), ADA, LINK + "2")

    assert len(mailer.sent) == 2


async def test_when_the_mail_server_is_down_nothing_is_marked_sent_and_the_next_delivery_sends_it(
    notifications: Notifications, mailer
):
    event_id = UUID(int=7)
    mailer.down = True

    with pytest.raises(ConnectionError):
        await notifications.password_reset_requested(event_id, ADA, LINK)
    mailer.down = False
    await notifications.password_reset_requested(event_id, ADA, LINK)

    assert len(mailer.sent) == 1


async def test_a_user_auth_does_not_know_gets_nothing_and_the_event_is_over(notifications: Notifications, mailer):
    await notifications.password_reset_requested(uuid7(), UUID(int=99), LINK)

    assert mailer.sent == []


async def test_when_auth_is_down_nothing_is_marked_sent_and_the_next_delivery_sends_it(
    notifications: Notifications, mailer, auth: FakeAuthorEmails
):
    event_id = UUID(int=8)
    auth.down = True

    with pytest.raises(ConnectionError):
        await notifications.password_reset_requested(event_id, ADA, LINK)
    auth.down = False
    await notifications.password_reset_requested(event_id, ADA, LINK)

    assert len(mailer.sent) == 1
