import createClient, { type ClientOptions } from "openapi-fetch";

import { createSessionMiddleware } from "@/api/session-middleware";
import { config } from "@/config";

import type { paths } from "./schema";

/**
 * A client of video-catalog. The types come from the OpenAPI file of the service (schema.d.ts is generated, never
 * edited by hand). The feed and the page of a video are public: it sends no token and no cookie (decision 0034).
 * A test may hand over its own `fetch`.
 */
export function createVideoCatalogClient(fetch?: ClientOptions["fetch"]) {
  return createClient<paths>({ baseUrl: config.videoCatalogUrl, fetch });
}

/** The only way the client talks to video-catalog. */
export const videoCatalogClient = createVideoCatalogClient();

/**
 * The same service for what only a signed-in user may ask ("my videos"): it sends the access token and renews it when
 * the service answers 401, like the other clients of a service that checks the token (E10-S2).
 */
export function createAccountVideoCatalogClient(fetch?: ClientOptions["fetch"]) {
  const client = createVideoCatalogClient(fetch);
  client.use(createSessionMiddleware());
  return client;
}

export const accountVideoCatalogClient = createAccountVideoCatalogClient();
