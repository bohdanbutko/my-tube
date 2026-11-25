from uuid import UUID

import pytest
from in_memory import InMemoryDatabase, InMemoryUnitOfWork, RecordingMailer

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
def notifications(database: InMemoryDatabase, mailer: RecordingMailer) -> Notifications:
    return Notifications(lambda: InMemoryUnitOfWork(database), mailer)


async def test_the_author_gets_one_email_when_the_video_is_ready(notifications, mailer):
    await notifications.user_registered(AUTHOR, "author@example.com")
    await notifications.video_uploaded(VIDEO, AUTHOR, "Cats on a roof")

    await notifications.video_ready(VIDEO)

    [mail] = mailer.sent
    assert mail.to == "author@example.com"
    assert "Cats on a roof" in mail.subject
    assert "ready" in mail.body


async def test_an_event_that_comes_twice_sends_no_second_email(notifications, mailer):
    await notifications.user_registered(AUTHOR, "author@example.com")
    await notifications.video_uploaded(VIDEO, AUTHOR, "Cats on a roof")

    await notifications.video_ready(VIDEO)
    await notifications.video_ready(VIDEO)
    await notifications.video_uploaded(VIDEO, AUTHOR, "Cats on a roof")
    await notifications.user_registered(AUTHOR, "author@example.com")

    assert len(mailer.sent) == 1


@pytest.mark.parametrize("order", ["ready-first", "upload-first", "email-last"])
async def test_the_email_goes_out_whichever_of_the_three_things_is_learned_last(notifications, mailer, order):
    """The events come from three topics, so the author, the title, and the result of a video arrive in any order."""
    steps = {
        "email": lambda: notifications.user_registered(AUTHOR, "author@example.com"),
        "upload": lambda: notifications.video_uploaded(VIDEO, AUTHOR, "Cats on a roof"),
        "ready": lambda: notifications.video_ready(VIDEO),
    }
    sequence = {
        "ready-first": ["ready", "email", "upload"],
        "upload-first": ["upload", "ready", "email"],
        "email-last": ["email", "ready", "upload"],
    }[order]

    for step in sequence:
        assert mailer.sent == []  # nothing is sent until the three are known
        await steps[step]()

    assert [mail.to for mail in mailer.sent] == ["author@example.com"]


async def test_a_failure_tells_the_author_why_in_words(notifications, mailer):
    await notifications.user_registered(AUTHOR, "author@example.com")
    await notifications.video_uploaded(VIDEO, AUTHOR, "Cats on a roof")

    await notifications.video_failed(VIDEO, "too_long", "the video is 5 hours long")

    [mail] = mailer.sent
    assert "Cats on a roof" in mail.subject
    assert "too long" in mail.body.lower()


async def test_a_video_that_failed_and_is_processed_again_gets_a_second_email_when_it_is_ready(notifications, mailer):
    await notifications.user_registered(AUTHOR, "author@example.com")
    await notifications.video_uploaded(VIDEO, AUTHOR, "Cats on a roof")

    await notifications.video_failed(VIDEO, "transcoding_failed", "a hiccup")
    await notifications.video_ready(VIDEO)
    await notifications.video_ready(VIDEO)

    assert len(mailer.sent) == 2


async def test_when_the_mail_server_is_down_nothing_is_marked_sent_and_the_next_delivery_sends_it(
    notifications, mailer
):
    await notifications.user_registered(AUTHOR, "author@example.com")
    await notifications.video_uploaded(VIDEO, AUTHOR, "Cats on a roof")
    mailer.down = True

    with pytest.raises(ConnectionError):
        await notifications.video_ready(VIDEO)
    mailer.down = False
    await notifications.video_ready(VIDEO)  # the event is delivered again

    assert len(mailer.sent) == 1
