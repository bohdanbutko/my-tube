import { useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { Link } from "react-router";

import { follow } from "./stream";
import { useToasts } from "./toast-store";

const SHOWN_FOR_MS = 15000;

/**
 * Follows the notifications while a user is signed in and shows each one for a while. A result also makes the lists
 * stale (the feed, my videos), so what they show is up to date at once and not at the next look. So does each
 * connection: a result that came before it is not sent.
 */
export function NotificationToasts() {
  const queryClient = useQueryClient();
  const { toasts, add, dismiss } = useToasts();

  useEffect(() => {
    const controller = new AbortController();
    void follow({
      signal: controller.signal,
      onOpen: () => void queryClient.invalidateQueries({ queryKey: ["my-videos"] }),
      onEvent: (event) => {
        add(event);
        void queryClient.invalidateQueries({ queryKey: ["my-videos"] });
        if (event.kind === "video_ready")
          void queryClient.invalidateQueries({ queryKey: ["feed"] });
      },
    });
    return () => controller.abort();
  }, [add, queryClient]);

  useEffect(() => {
    const timers = toasts.map((toast) => setTimeout(() => dismiss(toast.id), SHOWN_FOR_MS));
    return () => timers.forEach(clearTimeout);
  }, [toasts, dismiss]);

  return (
    <div className="fixed right-4 bottom-4 z-50 flex w-80 max-w-[calc(100vw-2rem)] flex-col gap-3">
      {toasts.map((toast) => (
        <output
          key={toast.id}
          className="flex flex-col gap-1 rounded-xl border border-input bg-background p-4 shadow-lg"
        >
          <p className="font-medium">
            {toast.kind === "video_ready"
              ? `Your video "${toast.title}" is ready`
              : `Your video "${toast.title}" could not be processed`}
          </p>
          {toast.message && <p className="text-sm text-muted-foreground">{toast.message}</p>}
          <div className="mt-1 flex items-center justify-between text-sm">
            {toast.kind === "video_ready" ? (
              <Link to={`/videos/${toast.videoId}`} className="text-primary hover:underline">
                Watch
              </Link>
            ) : (
              <Link to="/my-videos" className="text-primary hover:underline">
                See my videos
              </Link>
            )}
            <button
              type="button"
              onClick={() => dismiss(toast.id)}
              className="text-muted-foreground hover:underline"
            >
              Dismiss
            </button>
          </div>
        </output>
      ))}
    </div>
  );
}
