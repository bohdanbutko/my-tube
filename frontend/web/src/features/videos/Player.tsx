import { useEffect, useRef, useState } from "react";

import { createHls, hlsSupported, manifestUrl } from "./hls";
import { useFileUrl } from "./use-file-url";

/** The player of a video: the native controls, nothing is loaded until the user presses play. */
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

  useEffect(() => {
    const element = video.current;
    if (failed || !element) return undefined;
    const hls = createHls(() => setFailed(true));
    hls.loadSource(manifestUrl(bucket, masterKey));
    hls.attachMedia(element);
    const load = () => hls.startLoad();
    element.addEventListener("play", load, { once: true });
    return () => {
      element.removeEventListener("play", load);
      hls.destroy();
    };
  }, [bucket, masterKey, failed]);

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
      />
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
