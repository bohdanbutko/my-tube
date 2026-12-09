import asyncio
import os
import subprocess
from pathlib import Path

import pytest

from video_processing.adapters.outbound.ffmpeg.toolkit import FfmpegToolkit
from video_processing.application.errors import UnplayableMedia
from video_processing.application.ports import MediaInfo

pytestmark = pytest.mark.integration

SECONDS = 8


def make_video(path: Path, size: str = "1280x720", audio: bool = True) -> Path:
    """A real file made by ffmpeg itself: a test picture with a tone."""
    command = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc=size={size}:rate=25:duration={SECONDS}"]
    if audio:
        command += ["-f", "lavfi", "-i", f"sine=duration={SECONDS}", "-c:a", "aac"]
    command += ["-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)]
    subprocess.run(command, check=True)
    return path


def script(path: Path, body: str) -> str:
    """A stand-in for the ffmpeg binary."""
    path.write_text(f"#!/bin/sh\n{body}\n")
    path.chmod(0o755)
    return str(path)


@pytest.fixture
def toolkit() -> FfmpegToolkit:
    return FfmpegToolkit()


async def test_probe_tells_the_duration_and_the_size(tmp_path: Path, toolkit: FfmpegToolkit):
    info = await toolkit.probe(make_video(tmp_path / "a.mp4", "640x360"))

    assert (info.width, info.height) == (640, 360)
    assert info.duration_seconds == pytest.approx(SECONDS, abs=0.5)
    assert info.frame_rate == 25


@pytest.mark.parametrize(
    ("rate", "expected"),
    [("30000/1001", pytest.approx(29.97, abs=0.01)), ("0/0", 0), ("25", 25), ("junk", 0)],
    ids=["ntsc", "unknown", "whole", "junk"],
)
async def test_probe_tells_the_frame_rate_as_a_number_and_zero_when_it_is_not_known(
    tmp_path: Path, rate: str, expected: float
):
    answer = (
        '{"format": {"format_name": "mov,mp4", "duration": "4"}, "streams": [{"codec_type": "video", '
        f'"width": 64, "height": 64, "avg_frame_rate": "{rate}"}}]}}'
    )
    toolkit = FfmpegToolkit(ffprobe=script(tmp_path / "ffprobe", f"echo '{answer}'"))

    assert (await toolkit.probe(tmp_path / "source")).frame_rate == expected


@pytest.mark.parametrize(
    "content",
    [b"just some text", b"#EXTM3U\n#EXT-X-VERSION:3\n#EXTINF:5,\n/etc/passwd\n#EXT-X-ENDLIST\n", b""],
    ids=["text", "playlist", "empty"],
)
async def test_probe_refuses_what_is_not_a_video(tmp_path: Path, toolkit: FfmpegToolkit, content: bytes):
    source = tmp_path / "source"
    source.write_bytes(content)

    with pytest.raises(UnplayableMedia) as failure:
        await toolkit.probe(source)

    assert failure.value.reason == "not_a_video"


async def test_probe_refuses_a_playlist_even_when_the_segments_are_there(tmp_path: Path, toolkit: FfmpegToolkit):
    """A playlist makes ffmpeg read the files it names, and the file is from a stranger."""
    source = tmp_path / "playlist.m3u8"  # ffmpeg may refuse a playlist without this name, but not every version does
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=duration=2", "-f", "hls", str(source)], check=True
    )
    plain = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(source)],
        check=True,
        capture_output=True,
        text=True,
    )
    assert float(plain.stdout) > 0  # it looks like a video; only its format gives it away

    with pytest.raises(UnplayableMedia) as failure:
        await toolkit.probe(source)

    assert failure.value.reason == "not_a_video"


@pytest.mark.parametrize(
    "answer",
    [
        '{"format": {"format_name": "mov,mp4"}, "streams": [{"codec_type": "video", "width": 64, "height": 64}]}',
        '{"format": {"format_name": "mov,mp4", "duration": "N/A"}, "streams": [{"codec_type": "video"}]}',
        '{"format": {"format_name": "mov,mp4", "duration": "4"}, "streams": [{"codec_type": "video"}]}',
        "not json at all",
    ],
    ids=["no-duration", "duration-not-a-number", "no-size", "not-json"],
)
async def test_probe_takes_an_answer_it_cannot_use_for_a_file_that_is_not_a_video(tmp_path: Path, answer: str):
    """Anything but `UnplayableMedia` is taken for a trouble of the moment, and the job would be tried for ever."""
    toolkit = FfmpegToolkit(ffprobe=script(tmp_path / "ffprobe", f"echo '{answer}'"))

    with pytest.raises(UnplayableMedia) as failure:
        await toolkit.probe(tmp_path / "source")

    assert failure.value.reason == "not_a_video"


async def test_probe_refuses_a_file_with_sound_only(tmp_path: Path, toolkit: FfmpegToolkit):
    source = tmp_path / "tone.m4a"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=duration=2", "-c:a", "aac", str(source)], check=True
    )

    with pytest.raises(UnplayableMedia) as failure:
        await toolkit.probe(source)

    assert failure.value.reason == "not_a_video"


async def test_transcode_makes_the_renditions_the_master_playlist_and_the_preview(
    tmp_path: Path, toolkit: FfmpegToolkit
):
    source = make_video(tmp_path / "a.mp4")
    output = tmp_path / "out"
    output.mkdir()

    result = await toolkit.transcode(source, await toolkit.probe(source), output)

    assert [r.name for r in result.renditions] == ["720p", "480p", "360p"]  # no upscaling to 1080p
    assert [(r.width, r.height) for r in result.renditions] == [(1280, 720), (854, 480), (640, 360)]
    assert (result.master_playlist, result.preview) == ("hls/master.m3u8", "preview.jpg")
    master = (output / result.master_playlist).read_text()
    for rendition in result.renditions:
        assert rendition.playlist.removeprefix("hls/") in master  # the master lies in the same folder
        assert f"BANDWIDTH={rendition.bitrate}" in master
        playlist = (output / rendition.playlist).read_text()
        assert "#EXT-X-ENDLIST" in playlist
        assert list((output / rendition.playlist).parent.glob("*.ts"))
    assert (output / result.preview).read_bytes().startswith(b"\xff\xd8")  # a JPEG


async def test_transcode_of_a_small_video_keeps_its_own_size(tmp_path: Path, toolkit: FfmpegToolkit):
    source = make_video(tmp_path / "a.mp4", "320x240", audio=False)
    output = tmp_path / "out"
    output.mkdir()

    result = await toolkit.transcode(source, await toolkit.probe(source), output)

    assert [(r.name, r.width, r.height) for r in result.renditions] == [("240p", 320, 240)]


def sizes_of(output: Path, result) -> list[int]:
    """The bytes of the segments of each rendition, the highest first."""
    return [sum(f.stat().st_size for f in (output / r.playlist).parent.glob("*.ts")) for r in result.renditions]


async def test_the_size_of_a_rendition_follows_the_picture_not_the_target_bitrate(
    tmp_path: Path, toolkit: FfmpegToolkit
):
    """With a fixed bitrate a simple picture was made as big as the target, and a small rendition of it bigger than a
    large one."""
    source = make_video(tmp_path / "simple.mp4")
    output = tmp_path / "out"
    output.mkdir()

    result = await toolkit.transcode(source, await toolkit.probe(source), output)

    sizes = sizes_of(output, result)
    assert sizes == sorted(sizes, reverse=True)
    assert len(set(sizes)) == len(sizes)


async def test_a_picture_that_is_hard_to_encode_stays_under_the_target_bitrate(tmp_path: Path, toolkit: FfmpegToolkit):
    source = tmp_path / "noisy.mp4"
    picture = f"testsrc2=size=1280x720:rate=25:duration={SECONDS},noise=alls=20:allf=t"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", picture, "-c:v", "libx264", "-pix_fmt", "yuv420p"]
        + [str(source)],
        check=True,
    )
    output = tmp_path / "out"
    output.mkdir()

    result = await toolkit.transcode(source, await toolkit.probe(source), output)

    for rendition, size in zip(result.renditions, sizes_of(output, result), strict=True):
        assert size * 8 / SECONDS <= rendition.bitrate * 1.15, rendition.name  # the ceiling holds, give or take


async def test_every_rendition_is_made_by_one_run_of_ffmpeg_that_reads_the_source_once(tmp_path: Path):
    calls = tmp_path / "calls"
    toolkit = FfmpegToolkit(ffmpeg=script(tmp_path / "ffmpeg", f'echo "$@" >> {calls}'))
    output = tmp_path / "out"
    output.mkdir()

    await toolkit.transcode(tmp_path / "source", MediaInfo(8, 1280, 720), output)

    runs = calls.read_text().splitlines()
    assert len(runs) == 2  # the renditions together, and the preview
    assert all(f"{name}/index.m3u8" in runs[0] for name in ("720p", "480p", "360p"))


async def test_a_failed_ffmpeg_is_a_video_that_cannot_be_done(tmp_path: Path):
    toolkit = FfmpegToolkit(ffmpeg=script(tmp_path / "ffmpeg", "echo boom >&2; exit 1"))

    with pytest.raises(UnplayableMedia) as failure:
        await toolkit.transcode(tmp_path / "source", MediaInfo(8, 1280, 720), tmp_path)

    assert failure.value.reason == "transcoding_failed"


async def test_cancelling_stops_the_process_of_ffmpeg(tmp_path: Path):
    pid_file = tmp_path / "pid"
    toolkit = FfmpegToolkit(ffmpeg=script(tmp_path / "ffmpeg", f"echo $$ > {pid_file}; exec sleep 60"))
    task = asyncio.create_task(toolkit.transcode(tmp_path / "source", MediaInfo(8, 1280, 720), tmp_path))
    while not pid_file.exists() or not pid_file.read_text().strip():
        await asyncio.sleep(0.05)
    pid = int(pid_file.read_text())

    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        async with asyncio.timeout(5):  # the stand-in sleeps for a minute: it ends sooner only if it is killed
            await task

    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)
