import type { ClientOptions } from "openapi-fetch";

import { createSessionMiddleware } from "@/api/session-middleware";

import { createAuthClient } from "./client";

/**
 * The client of auth for what a signed-in user does with their own account (the access token says whose it is): it sends
 * the token and, when auth answers 401, renews it and repeats the request, like the clients of the other services. A
 * wrong password is a 403, so it is never taken for an expired token. A separate file from the client of auth itself:
 * the renewal uses that one, and the two would import each other.
 */
export function createAccountClient(fetch?: ClientOptions["fetch"]) {
  const client = createAuthClient(fetch);
  client.use(createSessionMiddleware());
  return client;
}

export const accountClient = createAccountClient();
