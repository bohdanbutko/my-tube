import { http, HttpResponse, type RequestHandler } from "msw";
import { z } from "zod";

import type { components } from "@/api/user/schema";
import { config } from "@/config";

export type Profile = components["schemas"]["ProfileResponse"];

export const STORAGE = "http://storage.test";

export function profileOf(userId: string, changes: Partial<Profile> = {}): Profile {
  return {
    user_id: userId,
    display_name: `user-${userId.slice(-6)}`,
    bio: "",
    avatar: null,
    ...changes,
  };
}

/**
 * The user service and the storage behind its upload URL. `profiles` are the profiles it knows (the one of `me` can
 * change); `refusing` is the status the start of an upload answers with, when a test wants a refusal.
 */
export function fakeUsers(me: string, profiles: Profile[], refusing?: number) {
  const known = new Map(profiles.map((profile) => [profile.user_id, profile]));
  const state = {
    saved: [] as { authorization: string | null; body: unknown }[],
    started: [] as unknown[],
    uploaded: [] as { url: string; contentType: string | null; size: number }[],
    confirmed: [] as unknown[],
  };
  const mine = () => known.get(me) ?? profileOf(me);
  const handlers: RequestHandler[] = [
    http.get(`${config.userUrl}/profiles/:id`, ({ params }) => {
      const found = known.get(String(params.id));
      return found
        ? HttpResponse.json(found)
        : HttpResponse.json({ detail: "no such profile" }, { status: 404 });
    }),
    http.put(`${config.userUrl}/profile`, async ({ request }) => {
      const body = z
        .object({ display_name: z.string(), bio: z.string() })
        .parse(await request.json());
      state.saved.push({ authorization: request.headers.get("Authorization"), body });
      known.set(me, { ...mine(), ...body });
      return HttpResponse.json(mine());
    }),
    http.post(`${config.userUrl}/profile/avatar`, async ({ request }) => {
      const body = await request.json();
      state.started.push(body);
      if (refusing) return HttpResponse.json({ detail: "refused" }, { status: refusing });
      const { content_type } = z.object({ content_type: z.string() }).parse(body);
      return HttpResponse.json(
        {
          key: `${me}/picture`,
          url: `${STORAGE}/avatars/${me}/picture`,
          headers: { "Content-Type": content_type },
          expires_in: 600,
        },
        { status: 201 },
      );
    }),
    http.put(`${STORAGE}/avatars/*`, async ({ request }) => {
      state.uploaded.push({
        url: request.url,
        contentType: request.headers.get("Content-Type"),
        size: (await request.arrayBuffer()).byteLength,
      });
      return new HttpResponse(null, { status: 200 });
    }),
    http.post(`${config.userUrl}/profile/avatar/confirm`, async ({ request }) => {
      const body = z.object({ key: z.string() }).parse(await request.json());
      state.confirmed.push(body);
      known.set(me, { ...mine(), avatar: { bucket: "avatars", key: body.key } });
      return HttpResponse.json(mine());
    }),
  ];
  return { state, handlers };
}
