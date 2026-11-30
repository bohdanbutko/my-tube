from datetime import UTC, datetime, timedelta
from uuid import UUID

from in_memory import InMemoryMyVideos

from video_catalog.application.queries.get_my_videos import GetMyVideos, GetMyVideosHandler, MyVideo, MyVideosCursor
from video_catalog.domain.video import VideoStatus

NOW = datetime(2026, 10, 29, 12, 0, tzinfo=UTC)
ME = UUID("0191a0de-0000-7000-8000-0000000000aa")
SOMEBODY = UUID("0191a0de-0000-7000-8000-0000000000bb")


def video(number: int, status: VideoStatus = VideoStatus.UPLOADED) -> MyVideo:
    """Video `number` was uploaded `number` minutes after NOW: a greater number is a newer upload."""
    return MyVideo(
        video_id=UUID(f"0191a0de-0000-7000-8000-{number:012d}"),
        title=f"Video {number}",
        status=status,
        uploaded_at=NOW + timedelta(minutes=number),
        bucket=None,
        preview_key=None,
        duration_seconds=None,
        failure_reason=None,
        retryable=None,
    )


async def test_an_author_sees_only_their_own_videos_in_any_status_newest_upload_first():
    handler = GetMyVideosHandler(
        InMemoryMyVideos(
            [
                (ME, video(1, VideoStatus.READY)),
                (SOMEBODY, video(2)),
                (ME, video(3, VideoStatus.FAILED)),
                (ME, video(4)),
            ]
        )
    )

    page = await handler(GetMyVideos(ME, cursor=None, limit=20))

    assert [(i.title, i.status) for i in page.items] == [
        ("Video 4", VideoStatus.UPLOADED),
        ("Video 3", VideoStatus.FAILED),
        ("Video 1", VideoStatus.READY),
    ]
    assert page.next_cursor is None


async def test_a_page_that_is_not_the_last_names_where_the_next_one_starts():
    my_videos = InMemoryMyVideos([(ME, video(n)) for n in range(1, 6)])
    handler = GetMyVideosHandler(my_videos)

    first = await handler(GetMyVideos(ME, cursor=None, limit=2))
    second = await handler(GetMyVideos(ME, cursor=first.next_cursor, limit=2))

    assert [i.title for i in first.items] == ["Video 5", "Video 4"]
    assert first.next_cursor == MyVideosCursor(video(4).uploaded_at, video(4).video_id)
    assert [i.title for i in second.items] == ["Video 3", "Video 2"]
    assert my_videos.asked[0] == (ME, None, 3)  # one more than the page tells whether a next page exists
