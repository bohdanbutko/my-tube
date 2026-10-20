import type { Middleware } from "openapi-fetch";

import { refreshSession } from "@/features/auth/session";
import { useSession } from "@/features/auth/session-store";

/**
 * For the clients of the services other than auth: sends the access token, and when a service answers 401 renews the
 * token (one renewal for all the requests that failed together) and repeats the request once, so the user does not
 * notice that the token has expired (E10-S2). The client of auth does not use it: its own requests are the way to
 * log in and to renew.
 */
export function createSessionMiddleware(): Middleware {
  const sent = new Map<string, { original: Request; token: string | null }>();

  return {
    onRequest({ request, id }) {
      const token = useSession.getState().accessToken;
      sent.set(id, { original: request.clone(), token }); // kept whole, in case it must be repeated
      if (token) request.headers.set("Authorization", `Bearer ${token}`);
      return request;
    },

    async onResponse({ response, id }) {
      const attempt = sent.get(id);
      sent.delete(id);
      if (response.status !== 401 || !attempt || useSession.getState().status === "guest")
        return response;

      // A token that was renewed while this request was on its way needs no new renewal: only the repeat.
      const renewed =
        useSession.getState().accessToken !== attempt.token || (await refreshSession());
      const token = useSession.getState().accessToken;
      if (!renewed || !token) return response;

      const repeat = new Request(attempt.original);
      repeat.headers.set("Authorization", `Bearer ${token}`);
      return globalThis.fetch(repeat); // once: a second 401 is the answer, there is no loop
    },

    onError({ id }) {
      sent.delete(id);
    },
  };
}
