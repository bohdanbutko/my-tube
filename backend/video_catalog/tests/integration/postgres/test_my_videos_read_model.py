from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid7

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from video_catalog.application.queries.get_my_videos import MyVideosCursor
from video_catalog.domain.player_data import PlayerData, Rendition
from video_catalog.domain.video import Video, VideoStatus
from video_catalog.infrastructure.postgres.my_videos import PostgresMyVideosReadModel
from video_catalog.infrastructure.postgres.unit_of_work import PostgresUnitOfWork

pytestmark = pytest.mark.integration

NOW = datetime(2026, 10, 29, 12, 0, 0, 123456, tzinfo=UTC)
ME, SOMEBODY = uuid7(), uuid7()


def player_data(video_id: UUID) -> PlayerData:
    return PlayerData(
        "processed-videos",
        f"{video_id}/hls/master.m3u8",
        f"{video_id}/preview.jpg",
        12.5,
        (Rendition("360p", 640, 360, 928_000, f"{video_id}/hls/360p/index.m3u8"),),
    )


@pytest.fixture
def unit_of_work(engine: AsyncEngine) -> Callable[[], PostgresUnitOfWork]:
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    return lambda: PostgresUnitOfWork(sessions)


@pytest.fixture
def my_videos(engine: AsyncEngine) -> PostgresMyVideosReadModel:
    return PostgresMyVideosReadModel(async_sessionmaker(engine, expire_on_commit=False))


async def upload(unit_of_work, minutes: int, title: str, author: UUID = ME, video_id: UUID | None = None) -> Video:
    video_id = video_id or uuid7()
    async with unit_of_work() as uow:
        video = await uow.videos.get(video_id)
        video = video.register_upload(author, title, "A text", NOW + timedelta(minutes=minutes))
        await uow.videos.save(video)
        await uow.commit()
    return video


async def change(unit_of_work, video: Video, change: Callable[[Video], Video]) -> None:
    async with unit_of_work() as uow:
        await uow.videos.save(change(await uow.videos.get(video.video_id)))
        await uow.commit()


async def test_an_author_sees_their_videos_in_every_status_newest_upload_first_and_nobody_elses(
    unit_of_work, my_videos
):
    waiting = await upload(unit_of_work, 1, "Waiting")
    ready = await upload(unit_of_work, 2, "Ready")
    await change(unit_of_work, ready, lambda v: v.mark_ready(player_data(v.video_id), NOW + timedelta(minutes=9)))
    failed = await upload(unit_of_work, 3, "Failed")
    await change(unit_of_work, failed, lambda v: v.mark_failed("not_a_video", "no video stream"))
    await upload(unit_of_work, 4, "Not mine", author=SOMEBODY)

    items = await my_videos.after(ME, None, 10)

    assert [(i.title, i.status) for i in items] == [
        ("Failed", VideoStatus.FAILED),
        ("Ready", VideoStatus.READY),
        ("Waiting", VideoStatus.UPLOADED),
    ]
    by_title = {i.title: i for i in items}
    assert by_title["Waiting"].video_id == waiting.video_id
    assert by_title["Waiting"].uploaded_at == NOW + timedelta(minutes=1)
    assert (by_title["Waiting"].preview_key, by_title["Waiting"].duration_seconds) == (None, None)
    assert (by_title["Ready"].bucket, by_title["Ready"].preview_key, by_title["Ready"].duration_seconds) == (
        "processed-videos",
        f"{ready.video_id}/preview.jpg",
        12.5,
    )
    assert by_title["Failed"].failure_reason == "not_a_video"
    assert [by_title[t].retryable for t in ("Waiting", "Ready", "Failed")] == [None, None, False]


async def test_a_failed_video_says_whether_the_processing_could_be_done_again_and_a_restarted_one_says_nothing(
    unit_of_work, my_videos
):
    helped = await upload(unit_of_work, 1, "Can be helped")
    await change(unit_of_work, helped, lambda v: v.mark_failed("retries_exhausted", "3 attempts failed"))
    restarted = await upload(unit_of_work, 2, "Restarted")
    await change(unit_of_work, restarted, lambda v: v.mark_failed("retries_exhausted", "x").restart_processing())

    by_title = {i.title: i for i in await my_videos.after(ME, None, 10)}

    assert by_title["Can be helped"].retryable is True
    assert (by_title["Restarted"].status, by_title["Restarted"].failure_reason, by_title["Restarted"].retryable) == (
        VideoStatus.UPLOADED,
        None,
        None,
    )


async def test_a_video_whose_upload_event_has_not_been_read_is_not_listed(unit_of_work, my_videos):
    async with unit_of_work() as uow:  # a VideoReady that came first: no author yet
        video = await uow.videos.get(uuid7())
        await uow.videos.save(video.mark_ready(player_data(video.video_id), NOW))
        await uow.commit()

    assert await my_videos.after(ME, None, 10) == []


async def test_the_cursor_continues_after_the_video_it_names_and_the_page_is_no_longer_than_the_limit(
    unit_of_work, my_videos
):
    for minute in (1, 1, 2, 3, 4):  # two uploads at the same moment: the id breaks the tie
        await upload(unit_of_work, minute, f"Video {minute}")
    everything = await my_videos.after(ME, None, 10)

    page = await my_videos.after(ME, MyVideosCursor(everything[1].uploaded_at, everything[1].video_id), 2)

    assert page == everything[2:4]
    assert len(await my_videos.after(ME, None, 3)) == 3
