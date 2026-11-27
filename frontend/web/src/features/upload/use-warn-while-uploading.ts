import { useEffect } from "react";

import { usePending } from "./pending-uploads";

/** Asks the browser to confirm before a reload or a close while a file is on its way: they would cut the upload. */
export function useWarnWhileUploading() {
  const uploading = usePending((state) => state.items.some((item) => item.status === "uploading"));
  useEffect(() => {
    if (!uploading) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [uploading]);
}
