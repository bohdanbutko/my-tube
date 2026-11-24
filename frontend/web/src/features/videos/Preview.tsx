import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { fetchFile } from "@/api/video-streaming/files";
import { cn } from "@/lib/utils";

/**
 * An address for the bytes of a file that a page can put in `<img src>`. The browser holds the bytes for as long as the
 * address lives, so it is made when the bytes come and given back when the page lets go of them (or they change).
 */
function useObjectUrl(blob: Blob | undefined) {
  const [made, setMade] = useState<{ blob: Blob; url: string }>();
  useEffect(() => {
    if (!blob) return undefined;
    const url = URL.createObjectURL(blob);
    setMade({ blob, url }); // oxlint-disable-line react/set-state-in-effect -- the address is a resource outside React
    return () => URL.revokeObjectURL(url);
  }, [blob]);
  return made?.blob === blob ? made?.url : undefined;
}

/**
 * The preview of a video. A file of the player needs the token, which `<img src>` cannot send, so the bytes are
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
  const file = useQuery({
    queryKey: ["file", bucket, fileKey],
    queryFn: () => fetchFile(bucket, fileKey),
    staleTime: Infinity, // the file under a key does not change
  });
  const url = useObjectUrl(file.data);
  return (
    <div className={cn("aspect-video overflow-hidden rounded-xl bg-muted", className)}>
      {url && <img src={url} alt={`Preview of ${title}`} className="size-full object-cover" />}
    </div>
  );
}
