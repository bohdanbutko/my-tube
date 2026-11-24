import createClient, { type ClientOptions } from "openapi-fetch";

import { createSessionMiddleware } from "@/api/session-middleware";
import { config } from "@/config";

/**
 * The service of streaming is written in Rust and has no OpenAPI file, so what the client uses of it is described by
 * hand: a file is under `/files/{bucket}/{key}` and comes as bytes. The bucket and the key are what the catalog gives.
 */
interface Paths {
  [file: `/files/${string}`]: {
    get: {
      parameters: { query?: never; header?: never; path?: never; cookie?: never };
      requestBody?: never;
      responses: {
        200: { headers: Record<string, unknown>; content: { "application/octet-stream": Blob } };
      };
    };
  };
}

/**
 * A client of video-streaming: it sends the access token and, when the service answers 401, renews it and repeats the
 * request (E10-S2), as the other clients do. A test may hand over its own `fetch`.
 */
export function createVideoStreamingClient(fetch?: ClientOptions["fetch"]) {
  const client = createClient<Paths>({ baseUrl: config.videoStreamingUrl, fetch });
  client.use(createSessionMiddleware());
  return client;
}

/** The only way the client talks to video-streaming. */
export const videoStreamingClient = createVideoStreamingClient();
