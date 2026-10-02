# Flow: feed, video page, my videos

**Services:** frontend, video_catalog · **Phase:** P2 (event sourcing — P3, "my videos" — P4, editing — P5) · **Stories:** E6-S1…S9, E10-S4, E10-S6

## Steps

1. `video_catalog` creates a video on `VideoUploaded` (status `uploaded`).
2. It updates the status on `VideoReady` and `VideoFailed` from `video-processing`.
3. **Feed:** only ready videos, newest first, paginated.
4. **Video page:** metadata and player data.
5. **My videos:** authors see their own videos in any status.
6. **Editing:** the author changes the title and description through the catalog API.

## Notes

- From P3 on, the video is an event-sourced aggregate, and the feed and pages are read from projections (see `architecture/event-sourcing.md`). External behavior does not change during the switch.
- The aggregate rejects invalid status transitions.
