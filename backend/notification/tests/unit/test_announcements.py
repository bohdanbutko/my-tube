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
def notifications(database: InMemoryDatabase, mailer: RecordingMailer) -> Notifications:
    return Notifications(lambda: InMemoryUnitOfWork(database), mailer, FakeAuthorEmails())


async def test_the_author_is_told_in_the_application_when_the_video_is_ready_without_an_address_or_a_mail_server(
    notifications, database, mailer
):
    mailer.down = True  # and the address of the author is not known either
    await notifications.video_uploaded(VIDEO, AUTHOR, "Cats on a roof")

    await notifications.video_ready(VIDEO)

    [entry] = database.inbox
    assert (entry.user_id, entry.video_id, entry.kind, entry.title) == (AUTHOR, VIDEO, "video_ready", "Cats on a roof")


async def test_a_failure_is_told_with_the_reason_in_words(notifications, database):
    await notifications.video_uploaded(VIDEO, AUTHOR, "Cats on a roof")

    await notifications.video_failed(VIDEO, "not_a_video", "no video stream")

    [entry] = database.inbox
    assert entry.kind == "video_failed"
    assert entry.message is not None and "not a video" in entry.message


async def test_an_event_that_comes_twice_adds_no_second_entry(notifications, database):
    await notifications.video_uploaded(VIDEO, AUTHOR, "Cats on a roof")

    await notifications.video_ready(VIDEO)
    await notifications.video_ready(VIDEO)
    await notifications.video_uploaded(VIDEO, AUTHOR, "Cats on a roof")

    assert len(database.inbox) == 1


async def test_the_entry_waits_until_the_author_and_the_title_are_known(notifications, database):
    await notifications.video_ready(VIDEO)
    assert database.inbox == []

    await notifications.video_uploaded(VIDEO, AUTHOR, "Cats on a roof")

    assert [entry.video_id for entry in database.inbox] == [VIDEO]


async def test_the_entries_of_a_video_that_failed_and_is_processed_again_are_two(notifications, database):
    await notifications.video_uploaded(VIDEO, AUTHOR, "Cats on a roof")

    await notifications.video_failed(VIDEO, "transcoding_failed", "a hiccup")
    await notifications.video_ready(VIDEO)

    assert [entry.kind for entry in database.inbox] == ["video_failed", "video_ready"]
