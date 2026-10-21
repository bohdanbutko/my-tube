import createClient, { type ClientOptions } from "openapi-fetch";

import { createSessionMiddleware } from "@/api/session-middleware";
import { config } from "@/config";

import type { paths } from "./schema";

/**
 * A client of video-uploading. The types come from the OpenAPI file of the service (schema.d.ts is generated, never
 * edited by hand). It sends the access token and, when the service answers 401, renews it and repeats the request
 * (E10-S2), and it sends no cookie (decision 0034). A test may hand over its own `fetch`.
 */
export function createVideoUploadingClient(fetch?: ClientOptions["fetch"]) {
  const client = createClient<paths>({ baseUrl: config.videoUploadingUrl, fetch });
  client.use(createSessionMiddleware());
  return client;
}

/** The only way the client talks to video-uploading. */
export const videoUploadingClient = createVideoUploadingClient();
