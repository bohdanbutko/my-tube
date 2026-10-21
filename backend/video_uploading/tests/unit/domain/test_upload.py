from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid7

import pytest

from video_uploading.domain.details import Description, Title
from video_uploading.domain.errors import InvalidParts
from video_uploading.domain.events import VideoUploaded
from video_uploading.domain.upload import MAX_PARTS, MIN_PART_SIZE, Upload, UploadStatus, part_size_for

MiB = 1024 * 1024


def make(size: int, part_size: int = 16 * MiB) -> Upload:
    return Upload(
        id=uuid7(),
        author_id=uuid7(),
        title=Title("Cats"),
        description=Description(""),
        content_type="video/mp4",
        size=size,
        part_size=part_size,
        storage_upload_id="upload-1",
        status=UploadStatus.STARTED,
        created_at=datetime(2026, 10, 21, tzinfo=UTC),
    )


def test_the_part_size_is_the_preferred_one_while_the_file_needs_no_more_than_the_largest_number_of_parts():
    assert part_size_for(size=100 * MiB, preferred=16 * MiB) == 16 * MiB
    assert part_size_for(size=MAX_PARTS * 16 * MiB, preferred=16 * MiB) == 16 * MiB


def test_a_file_that_would_need_too_many_parts_gets_larger_parts():
    size = MAX_PARTS * 16 * MiB + 1

    part_size = part_size_for(size, preferred=16 * MiB)

    assert part_size > 16 * MiB
    assert -(-size // part_size) <= MAX_PARTS


def test_the_smallest_part_is_what_the_storage_accepts():
    assert MIN_PART_SIZE == 5 * MiB  # the rule of S3: every part but the last is at least 5 MiB


@pytest.mark.parametrize(
    ("size", "parts"),
    [(1, 1), (16 * MiB - 1, 1), (16 * MiB, 1), (16 * MiB + 1, 2), (50 * MiB, 4)],
)
def test_the_number_of_parts_covers_the_file(size: int, parts: int):
    assert make(size).parts_count == parts


def test_every_part_has_the_full_size_except_the_last_which_has_what_is_left():
    upload = make(size=40 * MiB)  # 16 + 16 + 8

    assert [upload.length_of_part(number) for number in (1, 2, 3)] == [16 * MiB, 16 * MiB, 8 * MiB]


def test_the_lengths_of_the_parts_add_up_to_the_size_of_the_file():
    upload = make(size=50 * MiB + 123)

    assert sum(upload.length_of_part(n) for n in range(1, upload.parts_count + 1)) == upload.size


def test_a_file_that_is_a_whole_number_of_parts_has_a_full_last_part():
    upload = make(size=32 * MiB)

    assert upload.length_of_part(2) == 16 * MiB


@pytest.mark.parametrize("number", [0, -1, 4])
def test_a_part_that_the_file_does_not_have_is_an_error(number: int):
    with pytest.raises(InvalidParts):
        make(size=40 * MiB).length_of_part(number)


def test_the_object_of_an_upload_is_named_by_the_id_of_the_video_only():
    upload = make(size=1)

    assert upload.object_key == f"{upload.id}/source"


def test_confirming_an_upload_gives_the_same_upload_with_the_new_status():
    upload = make(size=1)

    confirmed = upload.confirm()

    assert confirmed.status == UploadStatus.CONFIRMED
    assert replace(confirmed, status=UploadStatus.STARTED) == upload  # nothing else changed
    assert upload.status == UploadStatus.STARTED  # the upload is a value: the old one is as it was


def test_the_event_of_an_upload_has_what_the_next_services_need():
    upload = make(size=40 * MiB)

    event = VideoUploaded.of(upload)

    assert event == VideoUploaded(
        video_id=upload.id,
        author_id=upload.author_id,
        title="Cats",
        description="",
        content_type="video/mp4",
        size=40 * MiB,
        object_key=f"{upload.id}/source",
    )
