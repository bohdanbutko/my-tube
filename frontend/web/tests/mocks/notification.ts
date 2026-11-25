import { http, HttpResponse, type RequestHandler } from "msw";

import { config } from "@/config";

const encoder = new TextEncoder();

/** One server-sent event as the notification service writes it. */
export function sse(id: number, data: Record<string, unknown>): string {
  return `id: ${id}\nevent: notification\ndata: ${JSON.stringify(data)}\n\n`;
}

export function readyEvent(id: number, title = "Cats") {
  return sse(id, {
    video_id: `0191a0de-0000-7000-8000-${String(id).padStart(12, "0")}`,
    kind: "video_ready",
    title,
    message: null,
  });
}

/** A stream that sends `text` and then ends (as a connection that drops). */
export function streamOf(text: string, status = 200): Response {
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      controller.enqueue(encoder.encode(text));
      controller.close();
    },
  });
  return new HttpResponse(body, { status, headers: { "Content-Type": "text/event-stream" } });
}

/**
 * The notification service: each connection gets the next answer of `answers` (the last one again and again); it remembers
 * the `Authorization` and the `Last-Event-ID` of every connection.
 */
export function fakeNotifications(...answers: (string | number)[]) {
  const state = { authorizations: [] as (string | null)[], lastEventIds: [] as (string | null)[] };
  const handlers: RequestHandler[] = [
    http.get(`${config.notificationUrl}/notifications/stream`, ({ request }) => {
      const answer = answers[Math.min(state.authorizations.length, answers.length - 1)] ?? "";
      state.authorizations.push(request.headers.get("Authorization"));
      state.lastEventIds.push(request.headers.get("Last-Event-ID"));
      if (typeof answer === "number")
        return HttpResponse.json({ detail: "no" }, { status: answer });
      return streamOf(answer);
    }),
  ];
  return { state, handlers };
}

/** The notification service with a connection that stays open: the test decides when something is told. */
export function liveNotifications() {
  let controller: ReadableStreamDefaultController<Uint8Array> | undefined;
  const handlers: RequestHandler[] = [
    http.get(`${config.notificationUrl}/notifications/stream`, () => {
      const body = new ReadableStream<Uint8Array>({
        start(opened) {
          controller = opened;
        },
      });
      return new HttpResponse(body, { headers: { "Content-Type": "text/event-stream" } });
    }),
  ];
  return { handlers, tell: (text: string) => controller?.enqueue(encoder.encode(text)) };
}
