import { z } from "zod";

import { config } from "@/config";
import { refreshSession } from "@/features/auth/session";
import { useSession } from "@/features/auth/session-store";

import { createParser } from "./sse";

export interface NotificationEvent {
  id: string;
  videoId: string;
  kind: "video_ready" | "video_failed";
  title: string;
  message: string | null;
}

interface Options {
  onEvent: (event: NotificationEvent) => void;
  /** Called each time the connection is made: what happened before it is not sent, so the page looks for itself. */
  onOpen?: () => void;
  signal: AbortSignal;
  /** How long to wait before connecting again after the connection broke; it doubles with every failure in a row. */
  retryMs?: number;
  /** The longest pause between two tries while the service cannot be reached. */
  maxRetryMs?: number;
}

const RETRY_MS = 3000;
const MAX_RETRY_MS = 60_000; // every open tab asks, so an outage must not be met with a try every few seconds

function wait(ms: number, signal: AbortSignal): Promise<void> {
  return new Promise((resolve) => {
    const timer = setTimeout(resolve, ms);
    signal.addEventListener(
      "abort",
      () => {
        clearTimeout(timer);
        resolve();
      },
      { once: true },
    );
  });
}

const payload = z.object({
  video_id: z.string(),
  kind: z.enum(["video_ready", "video_failed"]),
  title: z.string(),
  message: z.string().nullable(),
});

function toEvent(id: string, data: string): NotificationEvent | null {
  try {
    const parsed = payload.safeParse(JSON.parse(data));
    if (!parsed.success) return null;
    const { video_id: videoId, kind, title, message } = parsed.data;
    return { id, videoId, kind, title, message };
  } catch {
    return null; // not JSON
  }
}

/**
 * Follows what the service tells the user, until `signal` stops it. The stream is read with `fetch`, not `EventSource`,
 * because only `fetch` can send the access token in a header (decision 0041). When the connection breaks it connects
 * again after a pause, saying the id of the last event it saw, so nothing that came meanwhile is missed. A 401 means the
 * token has expired: it is renewed and the connection is made again; when it cannot be renewed nobody is signed in and
 * the following ends.
 */
export async function follow({
  onEvent,
  onOpen,
  signal,
  retryMs = RETRY_MS,
  maxRetryMs = MAX_RETRY_MS,
}: Options): Promise<void> {
  let lastId: string | undefined;
  let renewed = false;
  let failures = 0; // in a row
  while (!signal.aborted) {
    try {
      const token = useSession.getState().accessToken;
      if (!token) return;
      const headers: Record<string, string> = { Authorization: `Bearer ${token}` };
      if (lastId !== undefined) headers["Last-Event-ID"] = lastId;
      const response = await fetch(`${config.notificationUrl}/notifications/stream`, {
        headers,
        signal,
      });
      if (response.status === 401 && !renewed) {
        renewed = true; // once: a token that is renewed and refused again is not a matter of renewing
        if (!(await refreshSession())) return;
        continue;
      }
      if (response.ok && response.body) {
        renewed = false;
        failures = 0;
        onOpen?.();
        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        const parser = createParser();
        for (;;) {
          const { done, value } = await reader.read();
          if (done) break;
          for (const event of parser.push(decoder.decode(value, { stream: true }))) {
            if (event.id !== undefined) lastId = event.id;
            const notification =
              event.event === "notification" ? toEvent(event.id ?? "", event.data) : null;
            if (notification) onEvent(notification);
          }
        }
      } else {
        failures += 1;
      }
    } catch {
      if (signal.aborted) return;
      failures += 1;
    }
    await wait(Math.min(retryMs * 2 ** Math.max(0, failures - 1), maxRetryMs), signal);
  }
}
