import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { MotionGlobalConfig } from "motion/react";
import { afterAll, afterEach, beforeEach } from "vitest";

import { useSession } from "@/features/auth/session-store";
import { queryClient } from "@/lib/query-client";

import { server } from "./mocks/server";

// The network is faked before a test file imports the client: openapi-fetch keeps the `fetch` it finds when it is
// created, so listening later (in beforeAll) would leave it with the real one. A request nobody described is a
// mistake of the test, not a call to a real service.
server.listen({ onUnhandledFrame: "error" });
afterEach(() => {
  cleanup(); // Testing Library cleans up by itself only when vitest globals are on
  server.resetHandlers();
});
afterAll(() => server.close());

// Every test starts as the application does: nobody known yet, nothing loaded.
beforeEach(() => {
  useSession.setState({ status: "loading", accessToken: null });
  queryClient.clear();
});

// The animations jump to their end in the tests, so a test sees the state the user ends up in.
MotionGlobalConfig.skipAnimations = true;
