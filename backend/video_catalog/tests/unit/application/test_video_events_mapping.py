from datetime import UTC, datetime, timedelta
from uuid import uuid7

import pytest
from in_memory import InMemoryDatabase, InMemoryUnitOfWork
from mytube_common.events import EventEnvelope

from video_catalog.application.commands.mark_video_failed import MarkVideoFailedHandler
from video_catalog.application.commands.mark_video_ready import MarkVideoReadyHandler
from video_catalog.application.commands.register_uploaded_video import RegisterUploadedVideoHandler
from video_catalog.application.commands.restart_processing import RestartProcessingHandler
from video_catalog.domain.video import VideoStatus
from video_catalog.presentation.messaging.video_events import (
    FAILED,
    READER_SCHEMAS,
    RETRY_REQUESTED,
    UPLOADED,
    video_event_handlers,
)


@pytest.fixture
def database() -> InMemoryDatabase:
    return InMemoryDatabase()


def handlers(database: InMemoryDatabase):
    def unit_of_work() -> InMemoryUnitOfWork:
        return InMemoryUnitOfWork(database)

    return video_event_handlers(
        RegisterUploadedVideoHandler(unit_of_work),
        MarkVideoReadyHandler(unit_of_work),
        MarkVideoFailedHandler(unit_of_work),
        RestartProcessingHandler(unit_of_work),
    )


def an_event(event_type: str, video_id, time: datetime | None = None, **payload) -> EventEnvelope:
    return EventEnvelope.create(
        event_type, "a_service", str(video_id), {"video_id": str(video_id), **payload}, time=time
    )


async def test_the_request_of_the_author_to_process_a_video_again_restarts_a_failed_one(database: InMemoryDatabase):
    video_id = uuid7()
    on = handlers(database)
    await on[UPLOADED](an_event(UPLOADED, video_id, author_id=str(uuid7()), title="A title", description=""))
    await on[FAILED](an_event(FAILED, video_id, reason="retries_exhausted", message="3 attempts failed"))
    assert database.videos[video_id].status == VideoStatus.FAILED

    await on[RETRY_REQUESTED](an_event(RETRY_REQUESTED, video_id))

    assert database.videos[video_id].status == VideoStatus.UPLOADED
    assert RETRY_REQUESTED in READER_SCHEMAS  # the consumer reads the new type


async def test_a_failure_of_the_second_try_read_before_the_request_that_started_it_leaves_the_video_failed(
    database: InMemoryDatabase,
):
    video_id = uuid7()
    on = handlers(database)
    requested = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
    await on[UPLOADED](an_event(UPLOADED, video_id, author_id=str(uuid7()), title="A title", description=""))
    await on[FAILED](
        an_event(FAILED, video_id, requested - timedelta(minutes=5), reason="retries_exhausted", message="m")
    )
    await on[FAILED](
        an_event(FAILED, video_id, requested + timedelta(seconds=3), reason="retries_exhausted", message="m")
    )

    await on[RETRY_REQUESTED](an_event(RETRY_REQUESTED, video_id, requested))

    assert database.videos[video_id].status == VideoStatus.FAILED
