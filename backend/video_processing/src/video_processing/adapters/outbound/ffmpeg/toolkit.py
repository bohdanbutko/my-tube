"""The media toolkit over the binaries of ffmpeg: ffprobe looks at the file, ffmpeg makes the HLS and the preview."""

import asyncio
import json
from dataclasses import dataclass
from pathlib import Path

from video_processing.application.errors import UnplayableMedia
from video_processing.application.ports import MediaInfo, RenditionFile, Transcoded
from video_processing.domain.events import FailureReason

SEGMENT_SECONDS = 6
AUDIO_BITRATE = 128_000
CRF = 23  # the quality of the picture: lower is better and bigger (the default of x264)
PREVIEW_AT = 0.1  # of the duration
PREVIEW_MAX_HEIGHT = 720
HLS = "hls"  # the folder of the playlists and segments in the output; the preview lies beside it
MASTER = f"{HLS}/master.m3u8"
PREVIEW = "preview.jpg"

# Playlists and lists of files to join make ffmpeg read other files, and the uploaded file is from a stranger.
CONTAINERS = {"mov", "mp4", "matroska", "webm", "avi", "mpegts", "mpeg", "flv", "asf", "ogg"}

LOCAL_FILES_ONLY = ["-protocol_whitelist", "file"]
H264 = ["-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p"]
AAC = ["-c:a", "aac", "-b:a", str(AUDIO_BITRATE), "-ac", "2"]


@dataclass(frozen=True)
class Step:
    height: int
    video_bitrate: int


LADDER = (Step(1080, 5_000_000), Step(720, 2_800_000), Step(480, 1_400_000), Step(360, 800_000))


class FfmpegToolkit:
    def __init__(self, ffmpeg: str = "ffmpeg", ffprobe: str = "ffprobe"):
        self._ffmpeg = ffmpeg
        self._ffprobe = ffprobe

    async def probe(self, path: Path) -> MediaInfo:
        command = [self._ffprobe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams"]
        code, out, _ = await self._run(*command, *LOCAL_FILES_ONLY, str(path))
        if code != 0:
            raise UnplayableMedia(FailureReason.NOT_A_VIDEO, "the file is not a media file")
        info = _media_info(out)
        if info is None:
            raise UnplayableMedia(FailureReason.NOT_A_VIDEO, "the file has no video that can be played")
        return info

    async def transcode(self, source: Path, info: MediaInfo, output: Path) -> Transcoded:
        steps = [s for s in LADDER if s.height <= info.height] or [Step(info.height, LADDER[-1].video_bitrate)]
        renditions = await self._renditions(source, info, steps, output)
        await self._preview(source, info, output)
        (output / MASTER).write_text(_master_playlist(renditions))
        return Transcoded(MASTER, PREVIEW, tuple(renditions))

    async def _renditions(self, source: Path, info: MediaInfo, steps: list[Step], output: Path) -> list[RenditionFile]:
        """One run of ffmpeg for all the renditions: the source is decoded once and scaled for each. Measured on a video
        of 3 minutes it took about 18% less time than a run for each rendition."""
        names = [f"{step.height}p" for step in steps]
        for name in names:
            (output / HLS / name).mkdir(parents=True)
        scaled = [f"[v{n}]scale=-2:{step.height}[o{n}]" for n, step in enumerate(steps)]
        split = f"[0:v]split={len(steps)}" + "".join(f"[v{n}]" for n in range(len(steps)))
        graph = ";".join([split, *scaled])
        arguments = ["-i", str(source), "-filter_complex", graph]
        for n, (step, name) in enumerate(zip(steps, names, strict=True)):
            folder = output / HLS / name
            ceiling = step.video_bitrate
            # The quality is fixed (CRF) and the bitrate has a ceiling: a simple picture gets fewer bits, a hard one is
            # held down by the ceiling. A fixed bitrate made a simple video as big as the target (3 times the source).
            video = [*H264, "-crf", str(CRF), "-maxrate", str(ceiling), "-bufsize", str(2 * ceiling)]
            keyframes = ["-force_key_frames", f"expr:gte(t,n_forced*{SEGMENT_SECONDS})"]
            hls = ["-f", "hls", "-hls_time", str(SEGMENT_SECONDS), "-hls_playlist_type", "vod"]
            files = ["-hls_segment_filename", str(folder / "segment_%05d.ts"), str(folder / "index.m3u8")]
            arguments += ["-map", f"[o{n}]", "-map", "0:a:0?", *video, *keyframes, *AAC, *hls, *files]
        await self._ffmpeg_must_succeed(*arguments)
        return [
            RenditionFile(
                name=name,
                width=round(info.width * step.height / info.height / 2) * 2,
                height=step.height,
                bitrate=step.video_bitrate + AUDIO_BITRATE,  # the most it can be: what the master playlist promises
                playlist=f"{HLS}/{name}/index.m3u8",
            )
            for step, name in zip(steps, names, strict=True)
        ]

    async def _preview(self, source: Path, info: MediaInfo, output: Path) -> None:
        at = f"{info.duration_seconds * PREVIEW_AT:.3f}"
        scale = f"scale=-2:min({PREVIEW_MAX_HEIGHT}\\,ih)"
        frame = ["-frames:v", "1", "-vf", scale, "-q:v", "3"]
        await self._ffmpeg_must_succeed("-ss", at, "-i", str(source), *frame, str(output / PREVIEW))

    async def _ffmpeg_must_succeed(self, *arguments: str) -> None:
        code, _, error = await self._run(self._ffmpeg, "-nostdin", "-v", "error", "-y", *LOCAL_FILES_ONLY, *arguments)
        if code != 0:
            raise UnplayableMedia(FailureReason.TRANSCODING_FAILED, f"ffmpeg failed: {error.strip()[-500:]}")

    @staticmethod
    async def _run(*command: str) -> tuple[int, str, str]:
        process = await asyncio.create_subprocess_exec(
            *command, stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        try:
            out, error = await process.communicate()
        finally:
            if process.returncode is None:  # the task was cancelled: do not leave the process behind
                process.kill()
                await process.wait()
        assert process.returncode is not None
        return process.returncode, out.decode(errors="replace"), error.decode(errors="replace")


def _media_info(ffprobe_json: str) -> MediaInfo | None:
    """None when the answer of ffprobe is not that of a video that can be played."""
    try:
        found = json.loads(ffprobe_json)
        if not set(found["format"]["format_name"].split(",")) & CONTAINERS:
            return None
        video = next(
            (
                s
                for s in found["streams"]
                if s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic")
            ),
            None,
        )
        duration = float(found["format"]["duration"])
        if video is None or duration <= 0:
            return None
        return MediaInfo(duration, int(video["width"]), int(video["height"]), _frame_rate(video))
    except ValueError, KeyError, TypeError:
        return None


def _frame_rate(video: dict) -> float:
    """The average frames a second of a stream (`30000/1001`); 0 when ffprobe does not say."""
    try:
        numerator, _, denominator = str(video["avg_frame_rate"]).partition("/")
        return float(numerator) / float(denominator or 1)
    except ValueError, KeyError, ZeroDivisionError:
        return 0


def _master_playlist(renditions: list[RenditionFile]) -> str:
    lines = ["#EXTM3U", "#EXT-X-VERSION:3"]
    for r in renditions:
        playlist = r.playlist.removeprefix(f"{HLS}/")  # the master lies in the same folder
        lines += [f"#EXT-X-STREAM-INF:BANDWIDTH={r.bitrate},RESOLUTION={r.width}x{r.height}", playlist]
    return "\n".join(lines) + "\n"
