---
paths:
  - "src/video_processing/adapters/outbound/ffmpeg/**"
  - "tests/integration/test_ffmpeg_toolkit.py"
  - "mise.toml"
---

# ffmpeg

The work with ffmpeg is `FfmpegToolkit` (`adapters/outbound/ffmpeg/toolkit.py`), behind the port `MediaToolkit`.

- **`probe`** runs ffprobe. The file must be in a container of an allow-list (mp4/mov, matroska/webm, avi, mpegts, flv, asf, ogg…), have a video stream (not a cover picture), and a duration; otherwise `not_a_video`. The allow-list is on purpose: a playlist or a list of files to join makes ffmpeg read other files, and the file is from a stranger. Both binaries also run with `-protocol_whitelist file`.
- **`transcode`** runs ffmpeg once for all the renditions (H.264 + AAC, 6 s segments; the source is decoded once, `split` and `scale` feed an output for each): the ladder is 1080p, 720p, 480p, 360p **without upscaling** (a video smaller than 360p gets one rendition of its own size). The output is `hls/master.m3u8`, `hls/{name}/index.m3u8` with the segments, and `preview.jpg` (a frame at 10% of the duration). A failed ffmpeg is `transcoding_failed`. A cancelled task kills the process of ffmpeg and waits for it.
- **One run for all the renditions (I-10).** Measured on a video of 3 minutes (1080p, 47 MiB, 10 cores): a run for each rendition one after another 28.7 s, at the same time 26.2 s, one run with four outputs 23.6 s. The cost is that a failure is for the run as a whole (the error of ffmpeg is in the reason); the audio may be absent (`-map 0:a:0?`) and the master playlist is written by the toolkit itself.
- **Quality, not bitrate (I-11).** Each rendition is encoded with `-crf 23` (the default of x264) and a ceiling (`-maxrate` of the step of the ladder, `-bufsize` twice that), so a simple picture gets fewer bits and a hard one is held down by the ceiling. A fixed bitrate made a simple video as big as the target (a lower rendition could be bigger than a higher one). Same video: 234 MiB with the fixed bitrate, 136 MiB with CRF 23, SSIM against the source 0.998 and 0.994 to 0.997 (both above 0.99). The master playlist still promises the ceiling (`BANDWIDTH` is a peak). The video is synthetic (a test picture with a little noise): a real video may give other numbers, so measure on one before moving CRF.
- The tests make their videos with ffmpeg itself (`lavfi` test sources), so ffmpeg must be there to run them: mise installs it (`conda:ffmpeg` in `mise.toml`, the `mise_tools` input of `python-service.yml` in CI; apt was too slow on the runners), and a plain `pytest` outside mise (the VS Code Testing view) uses the `ffmpeg` of your `PATH`. A stand-in script plays the failed and the endless ffmpeg.
