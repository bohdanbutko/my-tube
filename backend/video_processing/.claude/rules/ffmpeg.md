---
paths:
  - "src/video_processing/adapters/outbound/ffmpeg/**"
  - "tests/integration/test_ffmpeg_toolkit.py"
  - "mise.toml"
---

# ffmpeg

The work with ffmpeg is `FfmpegToolkit` (`adapters/outbound/ffmpeg/toolkit.py`), behind the port `MediaToolkit`.

- **`probe`** runs ffprobe. The file must be in a container of an allow-list (mp4/mov, matroska/webm, avi, mpegts, flv, asf, ogg…), have a video stream (not a cover picture), and a duration; otherwise `not_a_video`. The allow-list is on purpose: a playlist or a list of files to join makes ffmpeg read other files, and the file is from a stranger. Both binaries also run with `-protocol_whitelist file`.
- **`transcode`** runs ffmpeg once per rendition (H.264 + AAC, 6 s segments): the ladder is 1080p, 720p, 480p, 360p **without upscaling** (a video smaller than 360p gets one rendition of its own size). The output is `hls/master.m3u8`, `hls/{name}/index.m3u8` with the segments, and `preview.jpg` (a frame at 10% of the duration). A failed ffmpeg is `transcoding_failed`. A cancelled task kills the process of ffmpeg and waits for it.
- One ffmpeg per rendition is slower than one run with all of them, but the audio may be absent, the master playlist is written by the toolkit itself, and a failed rendition is easy to name.
- The tests make their videos with ffmpeg itself (`lavfi` test sources), so ffmpeg must be there to run them: mise installs it (`conda:ffmpeg` in `mise.toml`, the `mise_tools` input of `python-service.yml` in CI; apt was too slow on the runners), and a plain `pytest` outside mise (the VS Code Testing view) uses the `ffmpeg` of your `PATH`. A stand-in script plays the failed and the endless ffmpeg.
