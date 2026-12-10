import { http, HttpResponse, type RequestHandler } from "msw";
import { z } from "zod";

import type { components } from "@/api/video-catalog/schema";
import { config } from "@/config";

export type FeedItem = components["schemas"]["FeedItemResponse"];
export type VideoPage = components["schemas"]["VideoPageResponse"];
export type MyVideo = components["schemas"]["MyVideoResponse"];

export const AUTHOR = "0191a0de-0000-7000-8000-0000000000aa";

/** A token that has the account in its `sub` (the client reads it; the signature is nobody's business here). */
export function tokenOf(account: string): string {
  const part = (value: object) =>
    btoa(JSON.stringify(value)).replaceAll("=", "").replaceAll("+", "-").replaceAll("/", "_");
  return `${part({ alg: "ES256" })}.${part({ sub: account })}.signature`;
}

/** Video `n` became ready `n` minutes after the first one: a greater number is a newer video. */
export function feedItem(n: number): FeedItem {
  return {
    video_id: `0191a0de-0000-7000-8000-${String(n).padStart(12, "0")}`,
    title: `Video ${n}`,
    author_id: AUTHOR,
    preview: { bucket: "processed-videos", key: `${n}/preview.jpg` },
    master_playlist_key: `${n}/hls/master.m3u8`,
    duration_seconds: 60 * n + 5,
    ready_at: new Date(Date.UTC(2026, 9, 29, 12, n)).toISOString(),
  };
}

export function videoPage(n: number): VideoPage {
  const item = feedItem(n);
  return {
    video_id: item.video_id,
    title: item.title,
    description: `About video ${n}`,
    author_id: item.author_id,
    ready_at: item.ready_at,
    duration_seconds: item.duration_seconds,
    preview: item.preview,
    playback: {
      bucket: "processed-videos",
      master_playlist_key: `${n}/hls/master.m3u8`,
      renditions: [
        {
          name: "360p",
          width: 640,
          height: 360,
          bitrate: 928000,
          playlist_key: `${n}/hls/360p/index.m3u8`,
        },
      ],
    },
  };
}

/** The catalog asks for the access token on every endpoint. */
function unauthorized() {
  return HttpResponse.json({ detail: "Not authenticated" }, { status: 401 });
}

/** A catalog that holds `items` (newest first). The cursor it hands out is the position of the next item. */
export function fakeCatalog(items: FeedItem[], editing: { status?: number } = {}) {
  const state = {
    feedRequests: [] as { cursor: string | null; limit: string | null }[],
    edits: [] as { videoId: string; authorization: string | null; body: unknown }[],
    texts: new Map<string, { title: string; description: string }>(), // what the author has set
  };
  const handlers: RequestHandler[] = [
    http.get(`${config.videoCatalogUrl}/videos`, ({ request }) => {
      if (!request.headers.get("Authorization")) return unauthorized();
      const url = new URL(request.url);
      const cursor = url.searchParams.get("cursor");
      const limit = Number(url.searchParams.get("limit") ?? 20);
      state.feedRequests.push({ cursor, limit: url.searchParams.get("limit") });
      const start = cursor === null ? 0 : Number(cursor);
      const page = items.slice(start, start + limit);
      const next = start + limit < items.length ? String(start + limit) : null;
      return HttpResponse.json({ items: page, next_cursor: next });
    }),
    http.get(`${config.videoCatalogUrl}/videos/:id`, ({ params, request }) => {
      if (!request.headers.get("Authorization")) return unauthorized();
      const found = items.findIndex((item) => item.video_id === params.id);
      if (found < 0) return HttpResponse.json({ detail: "no such video" }, { status: 404 });
      const page = videoPage(Number(items[found]?.title.replace("Video ", "")));
      return HttpResponse.json({ ...page, ...state.texts.get(page.video_id) });
    }),
    http.put(`${config.videoCatalogUrl}/videos/:id/details`, async ({ params, request }) => {
      const body = z
        .object({ title: z.string(), description: z.string() })
        .parse(await request.json());
      state.edits.push({
        videoId: String(params.id),
        authorization: request.headers.get("Authorization"),
        body,
      });
      if (editing.status)
        return HttpResponse.json({ detail: "refused" }, { status: editing.status });
      state.texts.set(String(params.id), body);
      return new HttpResponse(null, { status: 204 });
    }),
  ];
  return { state, handlers };
}

/** The streaming service: it gives a picture for every key unless told otherwise, and remembers who asked. */
export function fakeStreaming(options: { missing?: boolean } = {}) {
  const state = { authorizations: [] as (string | null)[], keys: [] as string[] };
  const handlers: RequestHandler[] = [
    http.get(`${config.videoStreamingUrl}/files/*`, ({ request }) => {
      state.authorizations.push(request.headers.get("Authorization"));
      state.keys.push(new URL(request.url).pathname);
      if (options.missing) return HttpResponse.json({ detail: "no such file" }, { status: 404 });
      return new HttpResponse(new Uint8Array([0xff, 0xd8, 0xff]), {
        headers: { "Content-Type": "image/jpeg" },
      });
    }),
  ];
  return { state, handlers };
}

/** A video of the signed-in author. Video `n` was uploaded `n` minutes after the first one. */
export function myVideo(
  n: number,
  status: MyVideo["status"],
  failureReason?: string,
  retryable = false,
): MyVideo {
  const ready = status === "ready";
  return {
    video_id: `0191a0de-0000-7000-8000-${String(n).padStart(12, "0")}`,
    title: `Video ${n}`,
    status,
    uploaded_at: new Date(Date.UTC(2026, 9, 29, 12, n)).toISOString(),
    preview: ready ? { bucket: "processed-videos", key: `${n}/preview.jpg` } : null,
    duration_seconds: ready ? 60 * n + 5 : null,
    failure_reason: failureReason ?? null,
    retryable: status === "failed" ? retryable : null,
  };
}

/**
 * "My videos" of the catalog: each request gets the next answer of `answers` (the last one again and again), so a test
 * can show a video that was processing and is ready a moment later. It remembers the `Authorization` it saw.
 */
export function fakeMyVideos(...answers: MyVideo[][]) {
  const state = { authorizations: [] as (string | null)[] };
  const handlers: RequestHandler[] = [
    http.get(`${config.videoCatalogUrl}/me/videos`, ({ request }) => {
      const items = answers[Math.min(state.authorizations.length, answers.length - 1)] ?? [];
      state.authorizations.push(request.headers.get("Authorization"));
      return HttpResponse.json({ items, next_cursor: null });
    }),
  ];
  return { state, handlers };
}
