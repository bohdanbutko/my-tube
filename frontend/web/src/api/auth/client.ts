import createClient, { type ClientOptions } from "openapi-fetch";

import { config } from "@/config";

import type { paths } from "./schema";

/**
 * A client of auth. The types come from the OpenAPI file of the service (schema.d.ts is generated, never edited by
 * hand), so a change of the API breaks the compilation where the client is used. `credentials: "include"` lets the
 * refresh cookie travel (decision 0034). A test may hand over its own `fetch`.
 */
export function createAuthClient(fetch?: ClientOptions["fetch"]) {
  return createClient<paths>({ baseUrl: config.authUrl, credentials: "include", fetch });
}

/** The only way the client talks to auth. */
export const authClient = createAuthClient();
