import { Events } from "hls.js";
import { useEffect, useRef, useState } from "react";

import { createHls, hlsSupported, manifestUrl } from "./hls";
import { loadPreferences, savePreferences } from "./player-preferences";
import { applyShortcut } from "./player-shortcuts";
import { useFileUrl } from "./use-file-url";

interface Quality {
  index: number;
  height: number;
}

const AUTO = -1; // the level that hls.js picks by the speed of the connection

/**
 * The player of a video: the native controls, nothing is loaded until the user presses play. On top of them: the quality
 * by hand (or by itself), the volume the viewer left, and the keys (space, k, j, l, the arrows, m).
 */
export function Player({
  title,
  bucket,
  masterKey,
  preview,
}: {
  title: string;
  bucket: string;
  masterKey: string;
  preview: { bucket: string; key: string };
}) {
  const video = useRef<HTMLVideoElement>(null);
  const poster = useFileUrl(preview.bucket, preview.key);
  const [failed, setFailed] = useState(!hlsSupported());
  const hls = useRef<ReturnType<typeof createHls> | null>(null);
  const [qualities, setQualities] = useState<Quality[]>([]);
  const [quality, setQuality] = useState(AUTO);

  useEffect(() => {
    const element = video.current;
    if (!element) return;
    const { volume, muted } = loadPreferences();
    element.volume = volume;
    element.muted = muted;
  }, []);

  useEffect(() => {
    const element = video.current;
    if (failed || !element) return undefined;
    const player = createHls(() => setFailed(true));
    hls.current = player;
    player.on(Events.MANIFEST_PARSED, () =>
      setQualities(
        player.levels
          .map((level, index) => ({ index, height: level.height }))
          .sort((a, b) => b.height - a.height),
      ),
    );
    player.loadSource(manifestUrl(bucket, masterKey));
    player.attachMedia(element);
    const load = () => player.startLoad();
    element.addEventListener("play", load, { once: true });
    return () => {
      element.removeEventListener("play", load);
      player.destroy();
      hls.current = null;
      setQualities([]);
      setQuality(AUTO);
    };
  }, [bucket, masterKey, failed]);

  const choose = (level: number) => {
    setQuality(level);
    if (hls.current) hls.current.currentLevel = level;
  };

  return (
    <div className="flex flex-col gap-2">
      {/* oxlint-disable-next-line jsx-a11y/media-has-caption -- the videos have no subtitles */}
      <video
        ref={video}
        controls
        preload="none"
        poster={poster}
        aria-label={title}
        className="aspect-video w-full rounded-xl bg-black"
        onKeyDown={(event) => {
          if (applyShortcut(event.currentTarget, event.key)) event.preventDefault();
        }}
        onVolumeChange={(event) =>
          savePreferences({ volume: event.currentTarget.volume, muted: event.currentTarget.muted })
        }
      />
      {qualities.length > 0 && (
        <label className="flex items-center gap-2 self-end text-sm text-muted-foreground">
          Quality
          <select
            value={quality}
            onChange={(event) => choose(Number(event.target.value))}
            className="rounded-md border border-input bg-background px-2 py-1 text-foreground"
          >
            <option value={AUTO}>Auto</option>
            {qualities.map((q) => (
              <option key={q.index} value={q.index}>
                {q.height}p
              </option>
            ))}
          </select>
        </label>
      )}
      {failed && (
        <p role="alert" className="text-sm text-muted-foreground">
          {hlsSupported()
            ? "The video cannot be played now."
            : "This browser cannot play the video."}
        </p>
      )}
    </div>
  );
}
