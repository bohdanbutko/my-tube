"""The media toolkit over the binaries of ffmpeg: ffprobe looks at the file, ffmpeg makes the HLS and the preview."""

import asyncio
import json
from dataclasses import dataclass
from pathlib import Path

from video_processing.application.errors import UnplayableMedia
from video_processing.application.ports import MediaInfo, RenditionFile, Transcoded

SEGMENT_SECONDS = 6
AUDIO_BITRATE = 128_000
PREVIEW_AT = 0.1  # of the duration
PREVIEW_MAX_HEIGHT = 720
HLS = "hls"  # the folder of the playlists and segments in the output; the preview lies beside it
MASTER = f"{HLS}/master.m3u8"
PREVIEW = "preview.jpg"

# The containers of the files that people upload. Anything else (a playlist, a list of files to join) is refused:
# those formats make ffmpeg read other files, and the file is from a stranger.
CONTAINERS = {"mov", "mp4", "matroska", "webm", "avi", "mpegts", "mpeg", "flv", "asf", "ogg"}


@dataclass(frozen=True)
class Step:
    height: int
    video_bitrate: int


LADDER = (Step(1080, 5_000_000), Step(720, 2_800_000), Step(480, 1_400_000), Step(360, 800_000))
READ_ONLY_FILES = ["-protocol_whitelist", "file"]


def _even(value: float) -> int:
    return round(value / 2) * 2


class FfmpegToolkit:
    def __init__(self, ffmpeg: str = "ffmpeg", ffprobe: str = "ffprobe"):
        self._ffmpeg = ffmpeg
        self._ffprobe = ffprobe

    async def probe(self, path: Path) -> MediaInfo:
        code, out, _ = await self._run(
            self._ffprobe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", *READ_ONLY_FILES,
            str(path),
        )  # fmt: skip
        if code != 0:
            raise UnplayableMedia("not_a_video", "the file is not a media file")
        found = json.loads(out)
        containers = set(found.get("format", {}).get("format_name", "").split(","))
        video = next(
            (
                s
                for s in found.get("streams", [])
                if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic")
            ),
            None,
        )
        duration = float(found.get("format", {}).get("duration", 0))
        if not containers & CONTAINERS or video is None or duration <= 0:
            raise UnplayableMedia("not_a_video", "the file has no video that can be played")
        return MediaInfo(duration, int(video["width"]), int(video["height"]))

    async def transcode(self, source: Path, info: MediaInfo, output: Path) -> Transcoded:
        steps = [s for s in LADDER if s.height <= info.height] or [Step(info.height, LADDER[-1].video_bitrate)]
        renditions = []
        for step in steps:
            renditions.append(await self._rendition(source, info, step, output))
        await self._preview(source, info, output)
        (output / MASTER).write_text(_master(renditions))
        return Transcoded(MASTER, PREVIEW, tuple(renditions))

    async def _rendition(self, source: Path, info: MediaInfo, step: Step, output: Path) -> RenditionFile:
        name = f"{step.height}p"
        (output / HLS / name).mkdir(parents=True)
        bitrate = str(step.video_bitrate)
        await self._ffmpeg_must_succeed(
            "-i", str(source), "-map", "0:v:0", "-map", "0:a:0?",
            "-vf", f"scale=-2:{step.height}",
            "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
            "-b:v", bitrate, "-maxrate", bitrate, "-bufsize", str(step.video_bitrate * 2),
            "-force_key_frames", f"expr:gte(t,n_forced*{SEGMENT_SECONDS})",
            "-c:a", "aac", "-b:a", str(AUDIO_BITRATE), "-ac", "2",
            "-f", "hls", "-hls_time", str(SEGMENT_SECONDS), "-hls_playlist_type", "vod",
            "-hls_segment_filename", str(output / HLS / name / "segment_%05d.ts"),
            str(output / HLS / name / "index.m3u8"),
        )  # fmt: skip
        return RenditionFile(
            name, _even(info.width * step.height / info.height), step.height,
            step.video_bitrate + AUDIO_BITRATE, f"{HLS}/{name}/index.m3u8",
        )  # fmt: skip

    async def _preview(self, source: Path, info: MediaInfo, output: Path) -> None:
        await self._ffmpeg_must_succeed(
            "-ss", f"{info.duration_seconds * PREVIEW_AT:.3f}", "-i", str(source),
            "-frames:v", "1", "-vf", f"scale=-2:min({PREVIEW_MAX_HEIGHT}\\,ih)", "-q:v", "3",
            str(output / PREVIEW),
        )  # fmt: skip

    async def _ffmpeg_must_succeed(self, *arguments: str) -> None:
        code, _, error = await self._run(self._ffmpeg, "-nostdin", "-v", "error", "-y", *READ_ONLY_FILES, *arguments)
        if code != 0:
            raise UnplayableMedia("transcoding_failed", f"ffmpeg failed: {error.strip()[-500:]}")

    async def _run(self, *command: str) -> tuple[int, str, str]:
        process = await asyncio.create_subprocess_exec(
            *command, stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        try:
            out, error = await process.communicate()
        finally:
            if process.returncode is None:  # cancelled: do not leave the process behind
                process.kill()
                await process.wait()
        assert process.returncode is not None
        return process.returncode, out.decode(errors="replace"), error.decode(errors="replace")


def _master(renditions: list[RenditionFile]) -> str:
    lines = ["#EXTM3U", "#EXT-X-VERSION:3"]
    for r in renditions:
        playlist = r.playlist.removeprefix(f"{HLS}/")  # the master lies in the same folder
        lines += [f"#EXT-X-STREAM-INF:BANDWIDTH={r.bitrate},RESOLUTION={r.width}x{r.height}", playlist]
    return "\n".join(lines) + "\n"
