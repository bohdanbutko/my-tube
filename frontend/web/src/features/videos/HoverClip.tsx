import { Events } from "hls.js";
import { useCallback, useEffect, useRef, useState } from "react";

import { createHls, manifestUrl } from "./hls";

const REST_MS = 400; // a pointer that stays this long on a card is resting, one that only passes is not
const CLIP_SECONDS = 15;
const LOWEST = 0; // hls.js numbers the levels from the smallest

/** Where there is a pointer that hovers, and the viewer has not asked for less movement. */
function canHover(): boolean {
  if (typeof window.matchMedia !== "function") return true;
  return (
    window.matchMedia("(hover: hover)").matches &&
    !window.matchMedia("(prefers-reduced-motion: reduce)").matches
  );
}

/** The start of the lowest rendition, silent, for as long as the clip is. It asks to end when it is over or cannot play. */
function Clip({
  bucket,
  masterKey,
  onEnd,
}: {
  bucket: string;
  masterKey: string;
  onEnd: () => void;
}) {
  const video = useRef<HTMLVideoElement>(null);
  useEffect(() => {
    const element = video.current;
    if (!element) return undefined;
    const hls = createHls(onEnd);
    hls.on(Events.MANIFEST_PARSED, () => {
      hls.currentLevel = LOWEST;
    });
    hls.loadSource(manifestUrl(bucket, masterKey));
    hls.attachMedia(element);
    hls.startLoad();
    element.play().catch(onEnd);
    return () => hls.destroy();
  }, [bucket, masterKey, onEnd]);

  return (
    <video
      ref={video}
      muted
      playsInline
      aria-hidden="true"
      onTimeUpdate={(event) => event.currentTarget.currentTime >= CLIP_SECONDS && onEnd()}
      className="absolute inset-0 size-full rounded-xl bg-black object-cover"
    />
  );
}

/**
 * Props for the element that holds the picture of a card, and the clip to put over it: a short silent clip plays when
 * the pointer rests on the card, and the still comes back when it leaves or the clip is over (I-33).
 */
export function useHoverClip(bucket: string, masterKey: string) {
  const [playing, setPlaying] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  useEffect(() => () => clearTimeout(timer.current), []);

  // Stable: the clip starts again when it is a new function, and the feed is drawn again for many reasons.
  const stop = useCallback(() => {
    clearTimeout(timer.current);
    setPlaying(false);
  }, []);
  return {
    handlers: {
      onPointerEnter: () => {
        if (canHover()) timer.current = setTimeout(() => setPlaying(true), REST_MS);
      },
      onPointerLeave: stop,
    },
    clip: playing ? <Clip bucket={bucket} masterKey={masterKey} onEnd={stop} /> : null,
  };
}
