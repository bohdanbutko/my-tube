import { http } from "msw";
import { setupServer } from "msw/node";

import { config } from "@/config";

/** A signed-in page follows the notifications; unless a test says otherwise nothing is ever told (the stream stays open). */
const quietStream = http.get(
  `${config.notificationUrl}/notifications/stream`,
  () => new Response(new ReadableStream(), { headers: { "Content-Type": "text/event-stream" } }),
);

/** The network of the tests: a test says what the services answer with `server.use(...)`. */
export const server = setupServer(quietStream);
