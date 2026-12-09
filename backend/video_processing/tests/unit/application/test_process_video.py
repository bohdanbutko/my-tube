import asyncio
import itertools
import shutil
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from uuid import UUID, uuid7

import pytest
from in_memory import INFO, NOW, RAW, FakeMedia, FakeStorage, InMemoryDatabase, units_of_work

from video_processing.application.errors import UnplayableMedia
from video_processing.application.process_video import Outcome, ProcessingLimits, ProcessVideo
from video_processing.domain.events import FailureReason, Rendition, VideoFailed, VideoReady
from video_processing.domain.job import JobStatus, TranscodingJob

PROCESSED = "processed-videos"
LIMITS = ProcessingLimits(
    max_duration_seconds=30 * 60,
    max_pixels=3840 * 2160,
    max_frame_rate=60,
    job_timeout_seconds=60 * 60,
    max_attempts=3,
)


@pytest.fixture
def database() -> InMemoryDatabase:
    return InMemoryDatabase()


@pytest.fixture
def storage() -> FakeStorage:
    return FakeStorage()


@pytest.fixture
def media() -> FakeMedia:
    return FakeMedia()


@pytest.fixture
def work_area(tmp_path: Path):
    @contextmanager
    def work_dir() -> Generator[Path]:
        path = tmp_path / uuid7().hex
        path.mkdir()
        try:
            yield path
        finally:
            shutil.rmtree(path)

    return work_dir


@pytest.fixture
def process(database, storage, media, work_area):
    runs = itertools.count(1)

    def make(*failing: bool, limits: ProcessingLimits = LIMITS) -> ProcessVideo:
        units = units_of_work(database, *failing)
        new_run = lambda: f"run-{next(runs)}"  # noqa: E731
        return ProcessVideo(lambda: next(units), storage, media, lambda: NOW, limits, PROCESSED, work_area, new_run)

    return make


def a_queued_job(database: InMemoryDatabase, storage: FakeStorage) -> UUID:
    video_id = uuid7()
    database.jobs[video_id] = TranscodingJob.new(video_id, RAW, NOW).enqueued(NOW)
    storage.objects[(RAW.bucket, RAW.key)] = b"the raw file"
    return video_id


def processed_keys(storage: FakeStorage) -> list[str]:
    return sorted(key for bucket, key in storage.uploaded if bucket == PROCESSED)


async def test_a_video_that_is_processed_again_writes_under_new_keys_and_the_files_of_the_run_before_go(
    process, database, storage
):
    # A file under a key never changes, so a browser may keep it for good (`immutable`): a new run has new keys.
    video_id = a_queued_job(database, storage)
    await process()(video_id, redelivered=False)
    database.jobs[video_id] = TranscodingJob.new(video_id, RAW, NOW).enqueued(NOW)

    await process()(video_id, redelivered=False)

    first, second = database.events
    assert first.preview_key == f"{video_id}/run-1/preview.jpg"
    assert second.preview_key == f"{video_id}/run-2/preview.jpg"
    assert {key.split("/")[1] for key in processed_keys(storage)} == {"run-2"}  # what nobody points to is not kept


async def test_the_files_of_a_run_that_died_before_are_removed_when_the_video_is_ready(process, database, storage):
    video_id = a_queued_job(database, storage)
    storage.uploaded[(PROCESSED, f"{video_id}/died/preview.jpg")] = b"half of a run"
    storage.uploaded[(PROCESSED, f"{uuid7()}/other-video/preview.jpg")] = b"somebody else's"

    await process()(video_id, redelivered=False)

    keys = processed_keys(storage)
    assert not [key for key in keys if "/died/" in key]
    assert [key for key in keys if "/other-video/" in key]  # only the files of this video
    assert [key for key in keys if "/run-1/" in key]


async def test_the_files_of_runs_before_are_removed_when_the_video_fails_for_good(process, database, storage, media):
    video_id = a_queued_job(database, storage)
    storage.uploaded[(PROCESSED, f"{video_id}/died/preview.jpg")] = b"half of a run"
    media.info = UnplayableMedia(FailureReason.NOT_A_VIDEO, "no video stream")

    await process()(video_id, redelivered=False)

    assert processed_keys(storage) == []


async def test_a_storage_that_cannot_remove_files_does_not_undo_a_result_that_is_told(process, database, storage):
    video_id = a_queued_job(database, storage)
    storage.delete_fails = True

    outcome = await process()(video_id, redelivered=False)

    assert outcome == Outcome.DONE
    assert database.jobs[video_id].status == JobStatus.READY


async def test_the_worker_that_did_not_tell_the_result_removes_its_own_files_and_not_the_other_s(
    process, database, storage, media
):
    video_id = a_queued_job(database, storage)
    media.entered, media.hold = asyncio.Event(), asyncio.Event()
    release_the_slow_one = media.hold
    slow = asyncio.create_task(process()(video_id, redelivered=False))
    await media.entered.wait()
    media.hold = media.entered = None
    await process()(video_id, redelivered=True)  # the second worker tells the result
    release_the_slow_one.set()
    await slow

    ready = database.events[0]
    keys = processed_keys(storage)
    assert keys and all(key.startswith(ready.master_playlist_key.rsplit("/", 2)[0]) for key in keys)


async def test_a_video_is_transcoded_its_files_are_stored_and_the_result_is_told(
    process, database, storage, media, work_area
):
    video_id = a_queued_job(database, storage)

    outcome = await process()(video_id, redelivered=False)

    assert outcome == Outcome.DONE
    assert database.jobs[video_id].status == JobStatus.READY
    assert sorted(key for bucket, key in storage.uploaded if bucket == PROCESSED) == [
        f"{video_id}/run-1/hls/720p/000.ts",
        f"{video_id}/run-1/hls/720p/index.m3u8",
        f"{video_id}/run-1/hls/master.m3u8",
        f"{video_id}/run-1/preview.jpg",
    ]
    assert database.events == [
        VideoReady(
            video_id=video_id,
            bucket="processed-videos",
            master_playlist_key=f"{video_id}/run-1/hls/master.m3u8",
            preview_key=f"{video_id}/run-1/preview.jpg",
            duration_seconds=INFO.duration_seconds,
            renditions=(Rendition("720p", 1280, 720, 2_800_000, f"{video_id}/run-1/hls/720p/index.m3u8"),),
        )
    ]
    assert not storage.work_dirs[0].exists()  # nothing of the video stays on the disk of the worker


@pytest.mark.parametrize(
    ("what", "reason"),
    [
        (UnplayableMedia(FailureReason.NOT_A_VIDEO, "the file has no video stream"), "not_a_video"),
        (UnplayableMedia(FailureReason.TRANSCODING_FAILED, "ffmpeg could not read the file"), "transcoding_failed"),
    ],
)
async def test_a_file_that_cannot_be_turned_into_a_video_fails_the_job_with_the_reason_instead_of_hanging(
    process, database, storage, media, what, reason
):
    video_id = a_queued_job(database, storage)
    media.info = what if reason == "not_a_video" else INFO
    media.transcode_fails = what if reason == "transcoding_failed" else None

    outcome = await process()(video_id, redelivered=False)

    assert outcome == Outcome.DONE  # the message is answered: this job will not get better by trying again
    assert (database.jobs[video_id].status, database.jobs[video_id].failure_reason) == (JobStatus.FAILED, reason)
    assert database.events == [VideoFailed(video_id, reason, what.message)]
    assert not [key for bucket, key in storage.uploaded if bucket == PROCESSED]


async def test_a_video_that_is_too_long_fails_before_any_work_is_done(process, database, storage, media):
    video_id = a_queued_job(database, storage)
    media.info = replace(INFO, duration_seconds=31 * 60)

    await process()(video_id, redelivered=False)

    assert database.jobs[video_id].failure_reason == "too_long"
    assert media.transcoded == 0


@pytest.mark.parametrize(
    "size",
    [
        dict(width=7680, height=4320, frame_rate=30),
        dict(width=2160, height=3840, frame_rate=240),
    ],
    ids=["8k", "4k-at-240-frames"],
)
async def test_a_video_with_more_pixels_or_frames_than_the_limits_allow_fails_before_any_work_is_done(
    process, database, storage, media, size
):
    video_id = a_queued_job(database, storage)
    media.info = replace(INFO, **size)

    outcome = await process()(video_id, redelivered=False)

    assert outcome == Outcome.DONE
    assert database.jobs[video_id].failure_reason == "too_large"
    assert media.transcoded == 0


async def test_a_video_at_the_limits_is_processed(process, database, storage, media):
    video_id = a_queued_job(database, storage)
    media.info = replace(INFO, width=3840, height=2160, frame_rate=60)

    await process()(video_id, redelivered=False)

    assert database.jobs[video_id].status == JobStatus.READY


async def test_a_raw_file_that_is_not_in_the_storage_fails_the_job(process, database, storage):
    video_id = a_queued_job(database, storage)
    del storage.objects[(RAW.bucket, RAW.key)]

    await process()(video_id, redelivered=False)

    assert database.jobs[video_id].failure_reason == "source_missing"
    assert [type(e) for e in database.events] == [VideoFailed]


async def test_a_message_for_a_job_that_a_worker_is_busy_with_is_answered_and_nothing_is_done_twice(
    process, database, storage, media
):
    video_id = a_queued_job(database, storage)
    database.jobs[video_id] = database.jobs[video_id].start(NOW)  # a worker has it

    outcome = await process()(video_id, redelivered=False)  # a second message of the same job

    assert outcome == Outcome.DONE
    assert (media.probed, database.events) == (0, [])
    assert database.jobs[video_id].status == JobStatus.PROCESSING


async def test_a_message_that_comes_back_for_a_job_in_process_means_the_worker_died_and_the_job_is_taken_over(
    process, database, storage
):
    video_id = a_queued_job(database, storage)
    database.jobs[video_id] = database.jobs[video_id].start(NOW)

    outcome = await process()(video_id, redelivered=True)

    assert outcome == Outcome.DONE
    assert database.jobs[video_id].status == JobStatus.READY
    assert len(database.events) == 1


@pytest.mark.parametrize("over", ["ready", "failed"])
async def test_a_message_for_a_job_that_is_over_is_answered_and_nothing_is_done(
    process, database, storage, media, over
):
    video_id = a_queued_job(database, storage)
    started = database.jobs[video_id].start(NOW)
    database.jobs[video_id] = started.finish(NOW) if over == "ready" else started.fail(FailureReason.NOT_A_VIDEO, NOW)

    for redelivered in (False, True):
        assert await process()(video_id, redelivered=redelivered) == Outcome.DONE

    assert (media.probed, database.events) == (0, [])


async def test_a_message_for_a_job_nobody_knows_is_answered(process, database, media):
    assert await process()(uuid7(), redelivered=False) == Outcome.DONE
    assert media.probed == 0


async def test_when_the_storage_is_down_the_job_goes_back_to_the_queue_and_the_message_is_to_be_tried_again(
    process, database, storage
):
    video_id = a_queued_job(database, storage)
    database.jobs[video_id] = database.jobs[video_id].enqueued(NOW - timedelta(hours=1))  # taken by the queue long ago
    storage.down = True

    outcome = await process()(video_id, redelivered=False)

    assert outcome == Outcome.RETRY
    assert (database.jobs[video_id].status, database.jobs[video_id].attempts) == (JobStatus.QUEUED, 1)
    assert database.jobs[video_id].enqueued_at == NOW  # the message of the next attempt is put in the queue now
    assert database.events == []

    storage.down = False
    assert await process()(video_id, redelivered=True) == Outcome.DONE  # the next try finds it ready to be taken
    assert database.jobs[video_id].status == JobStatus.READY


async def test_when_the_database_fails_at_the_end_the_work_is_not_lost_the_job_is_tried_again(
    process, database, storage
):
    video_id = a_queued_job(database, storage)

    # the claim is committed, the end is not, the give-back is
    outcome = await process(False, True)(video_id, redelivered=False)

    assert outcome == Outcome.RETRY
    assert (database.jobs[video_id].status, database.events) == (JobStatus.QUEUED, [])
    assert await process()(video_id, redelivered=True) == Outcome.DONE
    assert database.jobs[video_id].status == JobStatus.READY


async def test_when_even_the_give_back_fails_the_returning_message_takes_the_job_over(process, database, storage):
    video_id = a_queued_job(database, storage)
    storage.down = True

    # the claim is committed; the give-back is not
    outcome = await process(False, True)(video_id, redelivered=False)

    assert (outcome, database.jobs[video_id].status) == (Outcome.REQUEUE, JobStatus.PROCESSING)
    storage.down = False
    assert await process()(video_id, redelivered=True) == Outcome.DONE  # redelivered: the worker before it is gone
    assert database.jobs[video_id].status == JobStatus.READY


async def test_two_workers_that_both_finish_the_same_job_tell_it_once(process, database, storage, media, caplog):
    video_id = a_queued_job(database, storage)
    media.entered, media.hold = asyncio.Event(), asyncio.Event()
    release_the_slow_one = media.hold
    slow = asyncio.create_task(process()(video_id, redelivered=False))  # the first worker is slow ...
    await media.entered.wait()
    media.hold = media.entered = None

    assert await process()(video_id, redelivered=True) == Outcome.DONE  # ... and was thought dead: another takes over
    release_the_slow_one.set()
    assert await slow == Outcome.DONE  # the slow one gets to the end and finds the job over

    assert [type(event) for event in database.events] == [VideoReady]  # told once
    assert database.jobs[video_id].status == JobStatus.READY
    assert not [
        record for record in caplog.records if record.levelname == "ERROR"
    ]  # and it did not take it for a failure


async def test_a_worker_that_is_stopped_gives_its_job_back_before_it_goes(process, database, storage, media):
    video_id = a_queued_job(database, storage)
    media.entered, media.hold = asyncio.Event(), asyncio.Event()
    work = asyncio.create_task(process()(video_id, redelivered=False))
    await media.entered.wait()
    assert database.jobs[video_id].status == JobStatus.PROCESSING

    work.cancel()  # the grace period of the shutdown is over
    with pytest.raises(asyncio.CancelledError):
        await work

    assert (database.jobs[video_id].status, database.jobs[video_id].attempts) == (JobStatus.QUEUED, 0)  # not a failure
    assert database.events == []
    assert not storage.work_dirs[0].exists()


async def test_the_last_failed_attempt_fails_the_job_for_good_and_tells_the_video(process, database, storage):
    video_id = a_queued_job(database, storage)
    database.jobs[video_id] = replace(database.jobs[video_id], attempts=2)
    storage.down = True

    outcome = await process()(video_id, redelivered=False)

    assert outcome == Outcome.DEAD
    job = database.jobs[video_id]
    assert (job.status, job.failure_reason, job.attempts) == (JobStatus.FAILED, "retries_exhausted", 3)
    (event,) = database.events
    assert isinstance(event, VideoFailed) and event.reason == "retries_exhausted"
    assert "StorageUnavailable" in event.message  # what the last attempt died of


async def test_a_job_whose_workers_keep_dying_is_failed_without_running_it_again(process, database, storage, media):
    video_id = a_queued_job(database, storage)
    # two workers died with it, a third has it
    database.jobs[video_id] = replace(database.jobs[video_id].start(NOW), attempts=2)

    outcome = await process()(video_id, redelivered=True)

    assert outcome == Outcome.DEAD
    assert (database.jobs[video_id].status, database.jobs[video_id].failure_reason) == (
        JobStatus.FAILED,
        "retries_exhausted",
    )
    assert [e.reason for e in database.events if isinstance(e, VideoFailed)] == ["retries_exhausted"]
    assert media.probed == 0  # the job that may be killing the workers is not run again


async def test_the_files_of_the_runs_are_removed_when_the_job_fails_for_good_after_its_attempts(
    process, database, storage, media
):
    video_id = a_queued_job(database, storage)
    database.jobs[video_id] = replace(database.jobs[video_id], attempts=2)
    storage.uploaded[(PROCESSED, f"{video_id}/died/preview.jpg")] = b"half of a run"
    storage.uploaded[(PROCESSED, f"{uuid7()}/other-video/preview.jpg")] = b"somebody else's"
    media.transcode_fails = RuntimeError("ffmpeg crashed")

    outcome = await process()(video_id, redelivered=False)

    assert outcome == Outcome.DEAD
    assert [key.split("/")[1] for key in processed_keys(storage)] == ["other-video"]


async def test_the_files_of_the_runs_are_removed_when_the_workers_that_had_the_job_kept_dying(
    process, database, storage
):
    video_id = a_queued_job(database, storage)
    database.jobs[video_id] = replace(database.jobs[video_id].start(NOW), attempts=2)
    storage.uploaded[(PROCESSED, f"{video_id}/died/preview.jpg")] = b"half of a run"

    outcome = await process()(video_id, redelivered=True)

    assert outcome == Outcome.DEAD
    assert processed_keys(storage) == []


async def test_a_job_that_takes_longer_than_the_limit_is_a_failed_attempt_and_its_work_is_stopped(
    process, database, storage, media
):
    video_id = a_queued_job(database, storage)
    media.entered, media.hold = asyncio.Event(), asyncio.Event()  # the transcoding never ends
    limits = replace(LIMITS, job_timeout_seconds=0.1)

    outcome = await process(limits=limits)(video_id, redelivered=False)

    assert outcome == Outcome.RETRY
    assert (database.jobs[video_id].status, database.jobs[video_id].attempts) == (JobStatus.QUEUED, 1)
