import { cn } from "@/lib/utils";

import { useFileUrl } from "./use-file-url";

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
  const url = useFileUrl(bucket, fileKey);
  return (
    <div className={cn("aspect-video overflow-hidden rounded-xl bg-muted", className)}>
      {url && <img src={url} alt={`Preview of ${title}`} className="size-full object-cover" />}
    </div>
  );
}
