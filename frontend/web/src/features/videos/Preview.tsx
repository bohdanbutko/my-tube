import { useEffect, useRef, useState } from "react";

import { cn } from "@/lib/utils";

import { useFileUrl } from "./use-file-url";

const MARGIN = "300px"; // the picture is asked for a little before its card is seen

/** Turns true, for good, when the element comes near the screen; true at once where there is no observer. */
function useNearScreen<T extends Element>() {
  const ref = useRef<T>(null);
  const [near, setNear] = useState(typeof IntersectionObserver === "undefined");
  useEffect(() => {
    const element = ref.current;
    if (near || !element) return undefined;
    const observer = new IntersectionObserver(
      (entries) => entries.some((entry) => entry.isIntersecting) && setNear(true),
      { rootMargin: MARGIN },
    );
    observer.observe(element);
    return () => observer.disconnect();
  }, [near]);
  return { ref, near };
}

/**
 * The preview of a video, fetched when its card comes near the screen (I-12). A file of the player needs the token, which `<img src>` cannot send, so the bytes are
 * fetched with it and shown from here. While they are on their way, or when they cannot be had, the place stays.
 */
export function Preview({
  bucket,
  fileKey,
  title,
  className,
}: {
  bucket: string;
  fileKey: string;
  title: string;
  className?: string;
}) {
  const { ref, near } = useNearScreen<HTMLDivElement>();
  const url = useFileUrl(bucket, fileKey, near);
  return (
    <div ref={ref} className={cn("aspect-video overflow-hidden rounded-xl bg-muted", className)}>
      {url && <img src={url} alt={`Preview of ${title}`} className="size-full object-cover" />}
    </div>
  );
}
