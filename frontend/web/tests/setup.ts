import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { MotionGlobalConfig } from "motion/react";
import { afterAll, afterEach, beforeEach } from "vitest";

import { useSession } from "@/features/auth/session-store";
import { useToasts } from "@/features/notifications/toast-store";
import { queryClient } from "@/lib/query-client";

import { server } from "./mocks/server";

// The network is faked before a test file imports the client: openapi-fetch keeps the `fetch` it finds when it is
// created, so listening later (in beforeAll) would leave it with the real one. A request nobody described is a
// mistake of the test, not a call to a real service.
server.listen({ onUnhandledFrame: "error" });
// A query that fails shows its error at once; the application retries, a test must not wait for it.
queryClient.setDefaultOptions({ queries: { retry: false } });
afterEach(() => {
  cleanup(); // Testing Library cleans up by itself only when vitest globals are on
  server.resetHandlers();
});
afterAll(() => server.close());

// Every test starts as the application does: nobody known yet, nothing loaded.
beforeEach(() => {
  useSession.setState({ status: "loading", accessToken: null });
  useToasts.setState({ toasts: [] });
  queryClient.clear();
});

// jsdom has no object URLs: a picture the page makes from the bytes of a file is "blob:preview" here.
URL.createObjectURL = () => "blob:preview";
URL.revokeObjectURL = () => {};

// The animations jump to their end in the tests, so a test sees the state the user ends up in.
MotionGlobalConfig.skipAnimations = true;
