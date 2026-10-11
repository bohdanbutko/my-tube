# Flow: watching a video

**Services:** frontend, video_streaming (Rust) · **Phase:** P2 · **Stories:** E7-S1…S3, E10-S5

## Steps

1. The client gets the video data from the catalog video page (`video-catalog.md`).
2. The hls.js player requests the manifest from `video_streaming`.
3. `video_streaming` verifies the JWT signature and serves the manifest from object storage.
4. The player requests segments, each with the JWT. Resolution switches automatically based on network speed.

## Notes

- Only signed-in users can watch. There is no per-video permission check — every video is public.
- The JWT goes with every manifest and segment request: in hls.js the `Authorization` header is added via `xhrSetup`. Native HLS in Safari cannot do this, which is why hls.js is used.
- A request without a token or with an invalid token gets 401.
