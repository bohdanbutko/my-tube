import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";

import { config } from "@/config";
import { useSession } from "@/features/auth/session-store";
import { follow, type NotificationEvent } from "@/features/notifications/stream";

import { fakeNotifications, readyEvent } from "../../mocks/notification";
import { server } from "../../mocks/server";

/** Follows until `count` events came, then stops; the retry is short so a test does not wait. */
async function collect(count: number): Promise<NotificationEvent[]> {
  const events: NotificationEvent[] = [];
  const controller = new AbortController();
  await follow({
    signal: controller.signal,
    retryMs: 5,
    onEvent: (event) => {
      events.push(event);
      if (events.length === count) controller.abort();
    },
  });
  return events;
}

describe("following the notifications", () => {
  it("sends the access token and gives each event its type, title, and message", async () => {
    useSession.getState().setSignedIn("the-token");
    const service = fakeNotifications(readyEvent(1, "Cats"));

    server.use(...service.handlers);
    const [event] = await collect(1);

    expect(service.state.authorizations).toEqual(["Bearer the-token"]);
    expect(event).toMatchObject({ id: "1", kind: "video_ready", title: "Cats", message: null });
  });

  it("connects again when the connection drops, and says the last event it saw", async () => {
    useSession.getState().setSignedIn("the-token");
    const service = fakeNotifications(readyEvent(1), readyEvent(2));

    server.use(...service.handlers);
    const events = await collect(2);

    expect(events.map((event) => event.id)).toEqual(["1", "2"]);
    expect(service.state.lastEventIds).toEqual([null, "1"]);
  });

  it("says each time the connection is made", async () => {
    useSession.getState().setSignedIn("the-token");
    server.use(...fakeNotifications(readyEvent(1), readyEvent(2)).handlers);
    const onOpen = vi.fn<() => void>();
    const controller = new AbortController();
    let seen = 0;

    await follow({
      signal: controller.signal,
      retryMs: 5,
      onOpen,
      onEvent: () => {
        if (++seen === 2) controller.abort();
      },
    });

    expect(onOpen).toHaveBeenCalledTimes(2);
  });

  it("renews the token when the service says 401, and connects again with the new one", async () => {
    useSession.getState().setSignedIn("expired");
    const service = fakeNotifications(401, readyEvent(1));
    server.use(
      ...service.handlers,
      http.post(`${config.authUrl}/refresh`, () =>
        HttpResponse.json({ access_token: "renewed", token_type: "Bearer", expires_in: 900 }),
      ),
    );

    await collect(1);

    expect(service.state.authorizations).toEqual(["Bearer expired", "Bearer renewed"]);
  });

  it("stops when the token cannot be renewed: nobody is signed in", async () => {
    useSession.getState().setSignedIn("expired");
    const service = fakeNotifications(401);
    server.use(
      ...service.handlers,
      http.post(`${config.authUrl}/refresh`, () =>
        HttpResponse.json({ detail: "no" }, { status: 401 }),
      ),
    );
    const onEvent = vi.fn<(event: NotificationEvent) => void>();

    await follow({ signal: new AbortController().signal, retryMs: 5, onEvent });

    expect(service.state.authorizations).toHaveLength(1);
    expect(onEvent).not.toHaveBeenCalled();
  });
});

describe("when the service cannot be reached", () => {
  it("waits longer after every failure instead of asking at the same pace for as long as it lasts", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    useSession.getState().setSignedIn("the-token");
    let attempts = 0;
    server.use(
      http.get(`${config.notificationUrl}/notifications/stream`, () => {
        attempts += 1;
        return new HttpResponse(null, { status: 503 });
      }),
    );
    const controller = new AbortController();

    const running = follow({
      signal: controller.signal,
      retryMs: 1000,
      maxRetryMs: 8000,
      onEvent: () => {},
    });
    await vi.advanceTimersByTimeAsync(3500); // tries at 0, 1 s, 3 s (pauses of 1 s and 2 s); an even pace would make 4
    controller.abort();
    await running;

    expect(attempts).toBe(3);
    vi.useRealTimers();
  });
});
