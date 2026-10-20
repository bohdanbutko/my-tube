import "@testing-library/jest-dom/vitest";
import { afterAll, afterEach } from "vitest";

import { server } from "./mocks/server";

// The network is faked before a test file imports the client: openapi-fetch keeps the `fetch` it finds when it is
// created, so listening later (in beforeAll) would leave it with the real one. A request nobody described is a
// mistake of the test, not a call to a real service.
server.listen({ onUnhandledFrame: "error" });
afterEach(() => server.resetHandlers());
afterAll(() => server.close());
