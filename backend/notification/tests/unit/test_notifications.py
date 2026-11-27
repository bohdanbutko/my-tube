from uuid import UUID

import pytest
from in_memory import FakeAuthorEmails, InMemoryDatabase, InMemoryUnitOfWork, RecordingMailer

from notification.application.notifications import Notifications

AUTHOR = UUID("0191a0de-0000-7000-8000-0000000000aa")
VIDEO = UUID("0191a0de-0000-7000-8000-000000000001")


@pytest.fixture
def database() -> InMemoryDatabase:
    return InMemoryDatabase()


@pytest.fixture
def mailer() -> RecordingMailer:
    return RecordingMailer()


@pytest.fixture
def auth() -> FakeAuthorEmails:
    return FakeAuthorEmails({AUTHOR: "author@example.com"})


@pytest.fixture
def notifications(database: InMemoryDatabase, mailer: RecordingMailer, auth: FakeAuthorEmails) -> Notifications:
    return Notifications(lambda: InMemoryUnitOfWork(database), mailer, auth)


async def test_the_author_gets_one_email_when_the_video_is_ready(notifications, mailer):
    await notifications.video_uploaded(VIDEO, AUTHOR, "Cats on a roof")

    await notifications.video_ready(VIDEO)

    [mail] = mailer.sent
    assert mail.to == "author@example.com"
    assert "Cats on a roof" in mail.subject
    assert "ready" in mail.body


async def test_an_event_that_comes_twice_sends_no_second_email(notifications, mailer):
    await notifications.video_uploaded(VIDEO, AUTHOR, "Cats on a roof")

    await notifications.video_ready(VIDEO)
    await notifications.video_ready(VIDEO)
    await notifications.video_uploaded(VIDEO, AUTHOR, "Cats on a roof")

    assert len(mailer.sent) == 1


@pytest.mark.parametrize("order", ["ready-first", "upload-first"])
async def test_the_email_goes_out_whichever_of_the_two_things_is_learned_last(notifications, mailer, order):
    """The events come from two topics, so the author and the title of a video and its result arrive in any order."""
    steps = {
        "upload": lambda: notifications.video_uploaded(VIDEO, AUTHOR, "Cats on a roof"),
        "ready": lambda: notifications.video_ready(VIDEO),
    }
    first, last = (["ready", "upload"], ["upload", "ready"])[order == "upload-first"]

    await steps[first]()
    assert mailer.sent == []  # nothing is sent until both are known
    await steps[last]()

    assert [mail.to for mail in mailer.sent] == ["author@example.com"]


async def test_the_address_is_asked_of_auth_when_the_email_is_sent_so_a_changed_one_is_used(
    notifications, mailer, auth
):
    await notifications.video_uploaded(VIDEO, AUTHOR, "Cats on a roof")
    auth.emails[AUTHOR] = "new@example.com"  # the user changed it in auth after signing up

    await notifications.video_ready(VIDEO)

    assert [mail.to for mail in mailer.sent] == ["new@example.com"]


async def test_an_author_auth_does_not_know_gets_the_entry_in_the_application_and_no_email(
    notifications, mailer, auth, database
):
    auth.emails.clear()
    await notifications.video_uploaded(VIDEO, AUTHOR, "Cats on a roof")

    await notifications.video_ready(VIDEO)

    assert mailer.sent == []
    assert [entry.title for entry in database.inbox] == ["Cats on a roof"]


async def test_when_auth_is_down_the_event_fails_without_marking_the_email_sent_and_the_next_delivery_sends_it(
    notifications, mailer, auth
):
    await notifications.video_uploaded(VIDEO, AUTHOR, "Cats on a roof")
    auth.down = True

    with pytest.raises(ConnectionError):
        await notifications.video_ready(VIDEO)
    auth.down = False
    await notifications.video_ready(VIDEO)  # the event is delivered again

    assert len(mailer.sent) == 1


async def test_a_failure_tells_the_author_why_in_words(notifications, mailer):
    await notifications.video_uploaded(VIDEO, AUTHOR, "Cats on a roof")

    await notifications.video_failed(VIDEO, "too_long", "the video is 5 hours long")

    [mail] = mailer.sent
    assert "Cats on a roof" in mail.subject
    assert "too long" in mail.body.lower()


async def test_a_video_that_failed_and_is_processed_again_gets_a_second_email_when_it_is_ready(notifications, mailer):
    await notifications.video_uploaded(VIDEO, AUTHOR, "Cats on a roof")

    await notifications.video_failed(VIDEO, "transcoding_failed", "a hiccup")
    await notifications.video_ready(VIDEO)
    await notifications.video_ready(VIDEO)

    assert len(mailer.sent) == 2


async def test_when_the_mail_server_is_down_nothing_is_marked_sent_and_the_next_delivery_sends_it(
    notifications, mailer
):
    await notifications.video_uploaded(VIDEO, AUTHOR, "Cats on a roof")
    mailer.down = True

    with pytest.raises(ConnectionError):
        await notifications.video_ready(VIDEO)
    mailer.down = False
    await notifications.video_ready(VIDEO)  # the event is delivered again

    assert len(mailer.sent) == 1
