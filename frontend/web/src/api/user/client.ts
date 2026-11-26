import createClient, { type ClientOptions } from "openapi-fetch";

import { createSessionMiddleware } from "@/api/session-middleware";
import { config } from "@/config";

import type { paths } from "./schema";

/**
 * A client of the user service. A profile is public, but changing one needs the access token, so the client sends it
 * and renews it when the service answers 401, like the other clients of a service that checks the token.
 */
export function createUserClient(fetch?: ClientOptions["fetch"]) {
  const client = createClient<paths>({ baseUrl: config.userUrl, fetch });
  client.use(createSessionMiddleware());
  return client;
}

export const userClient = createUserClient();
