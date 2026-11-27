import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { fetchFile } from "@/api/video-streaming/files";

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

/** A file of the player, fetched with the token, as an address for `<img src>` or `poster` (undefined until it comes). */
export function useFileUrl(bucket: string, key: string, enabled = true) {
  const file = useQuery({
    queryKey: ["file", bucket, key],
    queryFn: () => fetchFile(bucket, key),
    staleTime: Infinity, // the file under a key does not change
    enabled,
  });
  return useObjectUrl(file.data);
}
