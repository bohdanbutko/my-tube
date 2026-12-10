import createClient, { type ClientOptions } from "openapi-fetch";

import { createSessionMiddleware } from "@/api/session-middleware";
import { config } from "@/config";

import type { paths } from "./schema";

/**
 * A client of video-catalog. The types come from the OpenAPI file of the service (schema.d.ts is generated, never
 * edited by hand). Every endpoint asks for the access token, so it is sent and renewed when the service answers 401,
 * like the other clients of a service that checks the token (E10-S2). A test may hand over its own `fetch`.
 */
export function createVideoCatalogClient(fetch?: ClientOptions["fetch"]) {
  const client = createClient<paths>({ baseUrl: config.videoCatalogUrl, fetch });
  client.use(createSessionMiddleware());
  return client;
}

/** The only way the client talks to video-catalog. */
export const videoCatalogClient = createVideoCatalogClient();
