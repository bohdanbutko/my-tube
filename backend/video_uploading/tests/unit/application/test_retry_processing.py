from datetime import datetime
from uuid import uuid7

import pytest
from in_memory import LIMITS, NOW, InMemoryDatabase, InMemoryUnitOfWork, MiB

from video_uploading.application.errors import QuotaExceeded, UploadNotFound
from video_uploading.application.retry_processing import RetryProcessing
from video_uploading.application.start_upload import StartUpload
from video_uploading.domain.events import ProcessingRetryRequested
from video_uploading.domain.upload import UploadStatus

AUTHOR = uuid7()


@pytest.fixture
def clock() -> list[datetime]:
    return [NOW]  # a test moves the time by putting another moment in


@pytest.fixture
def retry_processing(database: InMemoryDatabase, clock: list[datetime]) -> RetryProcessing:
    return RetryProcessing(lambda: InMemoryUnitOfWork(database), LIMITS, lambda: clock[0])


async def a_confirmed_upload(start_upload: StartUpload, database: InMemoryDatabase):
    video_id = (await start_upload(AUTHOR, "Cats", "Two cats", "video/mp4", 40 * MiB)).video_id
    database.uploads[video_id] = database.uploads[video_id].confirm()
    return video_id


async def test_the_author_of_a_confirmed_upload_asks_for_the_processing_again_and_the_event_goes_out(
    retry_processing: RetryProcessing, start_upload: StartUpload, database: InMemoryDatabase
):
    video_id = await a_confirmed_upload(start_upload, database)

    await retry_processing(AUTHOR, video_id)

    assert database.events == [ProcessingRetryRequested(video_id)]
    assert database.uploads[video_id].status == UploadStatus.CONFIRMED  # the upload itself is not touched


@pytest.mark.parametrize("who", ["somebody-else", "no-such-video", "not-confirmed"])
async def test_nothing_is_asked_for_an_upload_that_is_not_the_authors_or_not_there_or_not_sent(
    retry_processing: RetryProcessing, start_upload: StartUpload, database: InMemoryDatabase, who: str
):
    video_id = await a_confirmed_upload(start_upload, database)
    asker = uuid7() if who == "somebody-else" else AUTHOR
    if who == "no-such-video":
        video_id = uuid7()
    if who == "not-confirmed":
        started = (await start_upload(AUTHOR, "Dogs", "", "video/mp4", 40 * MiB)).video_id
        video_id = started

    with pytest.raises(UploadNotFound):
        await retry_processing(asker, video_id)

    assert database.events == []


async def test_a_video_can_be_asked_for_again_only_so_many_times(
    retry_processing: RetryProcessing, start_upload: StartUpload, database: InMemoryDatabase
):
    video_id = await a_confirmed_upload(start_upload, database)
    for _ in range(LIMITS.max_retry_requests):
        await retry_processing(AUTHOR, video_id)

    with pytest.raises(QuotaExceeded):
        await retry_processing(AUTHOR, video_id)

    assert len(database.events) == LIMITS.max_retry_requests  # the refused one wrote no event


async def test_the_limit_is_for_a_window_of_time_so_a_video_that_failed_again_later_can_be_asked_for_again(
    retry_processing: RetryProcessing, start_upload: StartUpload, database: InMemoryDatabase, clock: list[datetime]
):
    video_id = await a_confirmed_upload(start_upload, database)
    for _ in range(LIMITS.max_retry_requests):
        await retry_processing(AUTHOR, video_id)
    with pytest.raises(QuotaExceeded):
        await retry_processing(AUTHOR, video_id)

    clock[0] = NOW + LIMITS.retry_window
    await retry_processing(AUTHOR, video_id)

    assert len(database.events) == LIMITS.max_retry_requests + 1
