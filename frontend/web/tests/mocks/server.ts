import { setupServer } from "msw/node";

/** The network of the tests: a test says what the services answer with `server.use(...)`. */
export const server = setupServer();
