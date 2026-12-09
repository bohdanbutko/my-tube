from dataclasses import replace
from datetime import timedelta
from uuid import uuid7

from in_memory import NOW, InMemoryDatabase, InMemoryUnitOfWork, MiB

from video_uploading.application.clean_abandoned_uploads import CleanAbandonedUploads
from video_uploading.application.start_upload import StartUpload

MAX_AGE = timedelta(days=2)


async def test_an_upload_never_confirmed_is_forgotten_after_its_time_and_the_confirmed_and_the_recent_are_kept(
    start_upload: StartUpload, database: InMemoryDatabase
):
    old = (await start_upload(uuid7(), "Old", "", "video/mp4", 10 * MiB)).video_id
    confirmed = (await start_upload(uuid7(), "Confirmed", "", "video/mp4", 10 * MiB)).video_id
    database.uploads[confirmed] = database.uploads[confirmed].confirm()
    recent = (await start_upload(uuid7(), "Recent", "", "video/mp4", 10 * MiB)).video_id
    later = NOW + MAX_AGE + timedelta(seconds=1)
    database.uploads[recent] = replace(database.uploads[recent], created_at=later)
    clean = CleanAbandonedUploads(lambda: InMemoryUnitOfWork(database), lambda: later, MAX_AGE)

    deleted = await clean()

    assert deleted == 1
    assert old not in database.uploads
    assert {confirmed, recent} <= set(database.uploads)


async def test_a_cancelled_upload_is_forgotten_too_when_its_day_is_over(
    start_upload: StartUpload, database: InMemoryDatabase
):
    cancelled = (await start_upload(uuid7(), "Cancelled", "", "video/mp4", 10 * MiB)).video_id
    database.uploads[cancelled] = database.uploads[cancelled].cancel()
    clean = CleanAbandonedUploads(
        lambda: InMemoryUnitOfWork(database), lambda: NOW + MAX_AGE + timedelta(seconds=1), MAX_AGE
    )

    assert await clean() == 1
    assert cancelled not in database.uploads


async def test_nothing_is_forgotten_before_the_time(start_upload: StartUpload, database: InMemoryDatabase):
    await start_upload(uuid7(), "Fresh", "", "video/mp4", 10 * MiB)
    clean = CleanAbandonedUploads(lambda: InMemoryUnitOfWork(database), lambda: NOW + MAX_AGE, MAX_AGE)

    assert await clean() == 0
    assert len(database.uploads) == 1
