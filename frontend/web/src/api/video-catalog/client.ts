import createClient, { type ClientOptions } from "openapi-fetch";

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
