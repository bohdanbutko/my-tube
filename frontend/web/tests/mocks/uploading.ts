import { http, HttpResponse, type RequestHandler } from "msw";

import { config } from "@/config";

export const STORAGE = "http://storage.test";

// What the CORS rule of the bucket says: the browser asks before it sends a PUT from another origin.
const CORS = { "Access-Control-Allow-Origin": "*", "Access-Control-Expose-Headers": "ETag" };

interface Options {
  /** The size of a part the service chooses. */
  partSize: number;
  /** What the storage answers to the `attempt`-th try (1, 2, ...) of the part `number`; undefined is success. */
  storageStatus?: (number: number, attempt: number) => number | undefined;
  /** Parts the service sees as missing when the upload is confirmed, although the storage took them (once). */
  forgetOnComplete?: number[];
  /** The service keeps forgetting them every time, however often they are sent again. */
  keepForgetting?: boolean;
  /** The service refuses to start an upload: the account has used what it may ask (429). */
  tooManyUploads?: boolean;
  /** The storage waits for this promise before it takes these parts, so a test can look at the middle. */
  hold?: { numbers: number[]; until: Promise<void> };
}

/** A service of uploads and a storage, in one state: what a test needs to follow a file from the first PUT on. */
export function fakeUploading(options: Options) {
  const state = {
    started: 0, // how many uploads were started
    uploaded: new Map<number, number>(), // the parts the storage has: number -> bytes
    puts: [] as { number: number; length: number }[], // every PUT that arrived, in the order it arrived
    storageAuthorization: [] as (string | null)[], // the Authorization header the storage saw, if any
    signedFor: [] as number[], // every part a URL was asked for
    completed: 0,
    inFlight: 0,
    maxInFlight: 0,
    attempts: new Map<number, number>(),
    forgot: false,
    size: 0,
    handling: 0, // PUTs the storage has taken and not yet answered
  };
  const url = (path: string) => `${config.videoUploadingUrl}${path}`;
  const partsCount = () => Math.ceil(state.size / options.partSize);
  const lengthOf = (number: number) =>
    number < partsCount() ? options.partSize : state.size - (partsCount() - 1) * options.partSize;

  const handlers: RequestHandler[] = [
    http.post(url("/uploads"), async ({ request }) => {
      const body = (await request.json()) as { title: string; size: number }; // oxlint-disable-line typescript/no-unsafe-type-assertion
      if (!body.title.trim()) {
        return HttpResponse.json(
          {
            detail: [
              {
                loc: ["body", "title"],
                msg: "a title has 1 to 100 characters",
                type: "invalid_title",
              },
            ],
          },
          { status: 422 },
        );
      }
      if (options.tooManyUploads) {
        return HttpResponse.json(
          { detail: "Too many uploads or requests for this account" },
          { status: 429 },
        );
      }
      state.started += 1;
      state.size = body.size;
      return HttpResponse.json(
        { video_id: "video-1", part_size: options.partSize, parts_count: partsCount() },
        { status: 201 },
      );
    }),
    http.post(url("/uploads/:id/parts"), async ({ request }) => {
      const { numbers } = (await request.json()) as { numbers: number[] }; // oxlint-disable-line typescript/no-unsafe-type-assertion
      state.signedFor.push(...numbers);
      return HttpResponse.json({
        parts: numbers.map((number) => ({
          number,
          length: lengthOf(number),
          url: `${STORAGE}/raw/video-1/source?part=${number}&length=${lengthOf(number)}`,
        })),
        expires_at: "2026-10-21T13:00:00Z",
      });
    }),
    http.get(url("/uploads/:id"), () => {
      if (state.started === 0)
        return HttpResponse.json({ detail: "No such upload" }, { status: 404 });
      return HttpResponse.json({
        status: "started",
        part_size: options.partSize,
        parts_count: partsCount(),
        uploaded: [...state.uploaded].map(([number, size]) => ({ number, size })),
      });
    }),
    http.post(url("/uploads/:id/complete"), () => {
      const forget = options.forgetOnComplete ?? [];
      if (forget.length > 0 && (options.keepForgetting || !state.forgot)) {
        state.forgot = true;
        for (const number of forget) state.uploaded.delete(number);
      }
      const missing = Array.from({ length: partsCount() }, (_, i) => i + 1).filter(
        (number) => !state.uploaded.has(number),
      );
      if (missing.length > 0) {
        return HttpResponse.json(
          { detail: { message: "Some parts are not uploaded", missing_parts: missing } },
          { status: 409 },
        );
      }
      state.completed += 1;
      return HttpResponse.json({ video_id: "video-1", status: "confirmed" });
    }),
    http.options(`${STORAGE}/raw/:id/source`, () => {
      const allow = { "Access-Control-Allow-Methods": "PUT", "Access-Control-Allow-Headers": "*" };
      return new HttpResponse(null, { status: 204, headers: { ...CORS, ...allow } });
    }),
    http.put(`${STORAGE}/raw/:id/source`, async ({ request }) => {
      const params = new URL(request.url).searchParams;
      const number = Number(params.get("part"));
      const length = Number(params.get("length"));
      const attempt = (state.attempts.get(number) ?? 0) + 1;
      state.attempts.set(number, attempt);
      state.storageAuthorization.push(request.headers.get("authorization"));
      state.handling += 1;
      state.inFlight += 1;
      state.maxInFlight = Math.max(state.maxInFlight, state.inFlight);
      try {
        if (options.hold?.numbers.includes(number)) await options.hold.until;
        else await new Promise((resolve) => setTimeout(resolve, 5));
        const body = await request.arrayBuffer();
        state.puts.push({ number, length: body.byteLength });
        const status = options.storageStatus?.(number, attempt);
        if (status) return new HttpResponse(null, { status, headers: CORS });
        if (body.byteLength !== length)
          return new HttpResponse(null, { status: 403, headers: CORS }); // the signed length
        state.uploaded.set(number, body.byteLength);
        return new HttpResponse(null, { status: 200, headers: CORS });
      } finally {
        state.inFlight -= 1;
        state.handling -= 1;
      }
    }),
  ];
  /** Resolves when the storage has answered every PUT it took: a test must not leave a handler running into the next. */
  const idle = async () => {
    while (state.handling > 0) await new Promise((resolve) => setTimeout(resolve, 5));
  };
  return { handlers, state, idle };
}

/** The request of the author to process a failed video again (I-34): which videos were asked for, and who asked. */
export function fakeRetry(status = 202) {
  const state = { asked: [] as string[], authorizations: [] as (string | null)[] };
  const handlers: RequestHandler[] = [
    http.post(`${config.videoUploadingUrl}/uploads/:id/retry`, ({ params, request }) => {
      state.asked.push(String(params["id"]));
      state.authorizations.push(request.headers.get("Authorization"));
      return status === 202
        ? new HttpResponse(null, { status })
        : HttpResponse.json({ detail: "no" }, { status });
    }),
  ];
  return { state, handlers };
}

/** The author gives up an upload (a DELETE): which uploads were given up, and who asked. */
export function fakeCancelUpload(status = 204) {
  const state = { cancelled: [] as string[], authorizations: [] as (string | null)[] };
  const handlers: RequestHandler[] = [
    http.delete(`${config.videoUploadingUrl}/uploads/:id`, ({ params, request }) => {
      state.cancelled.push(String(params["id"]));
      state.authorizations.push(request.headers.get("Authorization"));
      return status === 204
        ? new HttpResponse(null, { status })
        : HttpResponse.json({ detail: "no" }, { status });
    }),
  ];
  return { state, handlers };
}
