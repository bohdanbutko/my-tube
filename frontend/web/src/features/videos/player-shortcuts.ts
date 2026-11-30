const SEEK_SECONDS = 5;
const SEEK_LONG_SECONDS = 10;
const VOLUME_STEP = 0.1;

/** What the keys act on: the parts of a video element that they read and change. */
export type ShortcutTarget = Pick<
  HTMLVideoElement,
  "paused" | "currentTime" | "duration" | "volume" | "muted" | "play" | "pause"
>;

const clamp = (value: number, low: number, high: number) => Math.min(high, Math.max(low, value));

/** Does what the key says to the video, and tells whether the key was one of the player's (so it is not also the browser's). */
export function applyShortcut(video: ShortcutTarget, key: string): boolean {
  const seek = (seconds: number) =>
    void (video.currentTime = clamp(video.currentTime + seconds, 0, video.duration));
  const louder = (step: number) => {
    // a rounded sum: 0.1 steps of a float drift (0.30000000000000004)
    video.volume = clamp(Math.round((video.volume + step) * 100) / 100, 0, 1);
    if (step > 0) video.muted = false;
  };
  switch (key) {
    case " ":
    case "k":
      void (video.paused ? video.play() : video.pause());
      return true;
    case "ArrowLeft":
      seek(-SEEK_SECONDS);
      return true;
    case "ArrowRight":
      seek(SEEK_SECONDS);
      return true;
    case "j":
      seek(-SEEK_LONG_SECONDS);
      return true;
    case "l":
      seek(SEEK_LONG_SECONDS);
      return true;
    case "ArrowUp":
      louder(VOLUME_STEP);
      return true;
    case "ArrowDown":
      louder(-VOLUME_STEP);
      return true;
    case "m":
      video.muted = !video.muted;
      return true;
    default:
      return false;
  }
}
