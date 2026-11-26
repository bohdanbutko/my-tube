import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";

import { config } from "@/config";

/** A signed-in page follows the notifications; unless a test says otherwise nothing is ever told (the stream stays open). */
const quietStream = http.get(
  `${config.notificationUrl}/notifications/stream`,
  () => new Response(new ReadableStream(), { headers: { "Content-Type": "text/event-stream" } }),
);

/** A signed-in page looks at the profile of the user and of the authors; unless a test says otherwise there is none. */
const noProfiles = http.get(`${config.userUrl}/profiles/:id`, () =>
  HttpResponse.json({ detail: "no such profile" }, { status: 404 }),
);

/** The network of the tests: a test says what the services answer with `server.use(...)`. */
export const server = setupServer(quietStream, noProfiles);
