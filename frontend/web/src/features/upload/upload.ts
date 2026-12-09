import { fieldErrors } from "@/api/validation-errors";
import { videoUploadingClient } from "@/api/video-uploading/client";

import { PartRejected, putPart } from "./put-part";
import { findUpload, forgetUpload, rememberUpload } from "./upload-record";

const FIELDS = ["title", "description", "content_type", "size"] as const;
type Field = (typeof FIELDS)[number];

export type UploadResult =
  | { ok: true; videoId: string }
  | { ok: false; reason: "invalid-input"; fields: Partial<Record<Field, string>> }
  | { ok: false; reason: "too-many" } // the account has too many uploads open or started today (429)
  | { ok: false; reason: "interrupted" } // the net, the storage, or the service failed: call again to go on
  | { ok: false; reason: "cancelled" };

export interface UploadInput {
  file: File;
  title: string;
  description: string;
  /** Called with the bytes that have gone so far and the size of the file. */
  onProgress?: (uploaded: number, total: number) => void;
  signal?: AbortSignal;
  /** Called with the id of the upload once it is known (started now, or found again), before any part goes. */
  onStarted?: (videoId: string) => void;
  /** How many parts go at the same moment. */
  concurrency?: number;
  /** The pause before the first repeat of a part, in milliseconds; it doubles with every repeat. */
  retryDelay?: number;
}

const CONCURRENCY = 3;
const TRIES = 3; // of one part
const RETRY_DELAY = 500;
const SIGN_BATCH = 50; // URLs asked for at once; the service accepts more (its setting is 100 by default)
const CONFIRMATIONS = 3; // how many times the missing parts are sent after the confirmation named them

class Interrupted extends Error {}
class TooMany extends Error {}

class Refused extends Error {
  readonly fields: Partial<Record<Field, string>>;

  constructor(fields: Partial<Record<Field, string>>) {
    super("the service refused the details of the video");
    this.fields = fields;
  }
}

interface Upload {
  videoId: string;
  partSize: number;
  partsCount: number;
  uploaded: Map<number, number>; // the parts the storage has: number -> bytes
}

/**
 * Uploads a video: starts the upload (or finds the one that was interrupted), sends the parts of the file straight to
 * the storage with the URLs the service signs, and confirms (decision 0036). It never throws: how it ended is the
 * result. After `interrupted` or `cancelled` call it again with the same file and it goes on with the missing parts.
 */
export async function uploadVideo(input: UploadInput): Promise<UploadResult> {
  try {
    return { ok: true, videoId: await run(input) };
  } catch (error) {
    if (error instanceof Refused)
      return { ok: false, reason: "invalid-input", fields: error.fields };
    if (error instanceof TooMany) return { ok: false, reason: "too-many" };
    if (error instanceof DOMException && error.name === "AbortError")
      return { ok: false, reason: "cancelled" };
    return { ok: false, reason: "interrupted" }; // Interrupted, or a network error of the service
  }
}

async function run(caller: UploadInput): Promise<string> {
  // A signal of the run: it follows the one of the caller, and the run itself fires it when a part has failed, to stop
  // the parts that are still on their way (they must not go on in the background after the run has ended).
  const stop = new AbortController();
  caller.signal?.addEventListener("abort", () => stop.abort(), { once: true });
  if (caller.signal?.aborted) stop.abort();
  const input = { ...caller, signal: stop.signal };
  const { file } = input;
  const progress = new Map<number, number>(); // bytes of each part that have gone, in flight or done
  const report = () =>
    input.onProgress?.(
      [...progress.values()].reduce((sum, bytes) => sum + bytes, 0),
      file.size,
    );

  const upload = (await resume(file)) ?? (await begin(input));
  input.onStarted?.(upload.videoId);
  for (const [number, size] of upload.uploaded) progress.set(number, size);
  report();

  const send = (numbers: number[]) =>
    sendParts(
      input,
      upload,
      numbers,
      () => stop.abort(),
      (number, bytes) => {
        progress.set(number, bytes);
        report();
      },
    );
  await send(missing(upload));
  for (let round = 1; ; round++) {
    const { data, error, response } = await videoUploadingClient.POST(
      "/uploads/{video_id}/complete",
      {
        params: { path: { video_id: upload.videoId } },
      },
    );
    if (data) {
      forgetUpload(file);
      return upload.videoId;
    }
    const lost = response.status === 409 ? missingParts(error) : [];
    if (lost.length === 0 || round >= CONFIRMATIONS) throw new Interrupted();
    for (const number of lost) {
      upload.uploaded.delete(number); // the service does not see them: send them again
      progress.delete(number);
    }
    await send(lost);
  }
}

/**
 * Gives up an upload that was not sent: the service drops its parts and it stops counting against the quota. It never
 * throws and asks for no answer: an upload the service cannot be told about is dropped by the rule of the bucket and
 * the cleaning of the service in the end.
 */
export async function discardUpload(videoId: string, file?: File): Promise<void> {
  try {
    await videoUploadingClient.DELETE("/uploads/{video_id}", {
      params: { path: { video_id: videoId } },
    });
  } catch {
    // no answer: see above
  }
  if (file) forgetUpload(file);
}

/** The upload the browser remembers for this file, if the service still knows it. */
async function resume(file: File): Promise<Upload | null> {
  const videoId = findUpload(file);
  if (!videoId) return null;
  const { data, response } = await videoUploadingClient.GET("/uploads/{video_id}", {
    params: { path: { video_id: videoId } },
  });
  if (response.status === 404) return null; // expired or aborted by the storage: a new one starts (and is remembered)
  if (!data) throw new Interrupted();
  return {
    videoId,
    partSize: data.part_size,
    partsCount: data.parts_count,
    uploaded: new Map(data.uploaded.map((part) => [part.number, part.size])),
  };
}

async function begin({ file, title, description }: UploadInput): Promise<Upload> {
  const { data, error, response } = await videoUploadingClient.POST("/uploads", {
    body: { title, description, content_type: file.type, size: file.size },
  });
  if (response.status === 422) throw new Refused(fieldErrors(error, FIELDS));
  if (response.status === 429) throw new TooMany();
  if (!data) throw new Interrupted();
  rememberUpload(file, data.video_id);
  return {
    videoId: data.video_id,
    partSize: data.part_size,
    partsCount: data.parts_count,
    uploaded: new Map(),
  };
}

const missing = (upload: Upload) =>
  Array.from({ length: upload.partsCount }, (_, index) => index + 1).filter(
    (number) => !upload.uploaded.has(number),
  );

/** The 409 of the confirmation names the parts the service does not see. */
function missingParts(error: unknown): number[] {
  const { detail } = (error ?? {}) as { detail?: { missing_parts?: number[] } };
  return detail?.missing_parts ?? [];
}

async function sendParts(
  input: UploadInput,
  upload: Upload,
  numbers: number[],
  onFailure: () => void,
  onBytes: (number: number, bytes: number) => void,
): Promise<void> {
  for (let from = 0; from < numbers.length; from += SIGN_BATCH) {
    const batch = numbers.slice(from, from + SIGN_BATCH);
    const urls = await sign(upload, batch);
    await inParallel(
      batch,
      input.concurrency ?? CONCURRENCY,
      async (number) => {
        const start = (number - 1) * upload.partSize;
        const body = input.file.slice(start, Math.min(start + upload.partSize, input.file.size));
        await sendWithRetries(input, upload, number, urls.get(number)!, body, onBytes);
        upload.uploaded.set(number, body.size);
        onBytes(number, body.size);
      },
      onFailure,
    );
  }
}

async function sendWithRetries(
  input: UploadInput,
  upload: Upload,
  number: number,
  url: string,
  body: Blob,
  onBytes: (number: number, bytes: number) => void,
): Promise<void> {
  for (let attempt = 1; ; attempt++) {
    try {
      return await putPart(url, body, (loaded) => onBytes(number, loaded), input.signal);
    } catch (error) {
      if (!(error instanceof PartRejected)) throw error; // cancelled
      if (attempt >= TRIES) throw new Interrupted();
      onBytes(number, 0);
      if (error.status === 403) {
        url = (await sign(upload, [number])).get(number)!; // the URL has expired: ask for a new one
      } else {
        await pause((input.retryDelay ?? RETRY_DELAY) * 2 ** (attempt - 1), input.signal);
      }
    }
  }
}

async function sign(upload: Upload, numbers: number[]): Promise<Map<number, string>> {
  const { data } = await videoUploadingClient.POST("/uploads/{video_id}/parts", {
    params: { path: { video_id: upload.videoId } },
    body: { numbers },
  });
  if (!data) throw new Interrupted();
  return new Map(data.parts.map((part) => [part.number, part.url]));
}

/**
 * Runs the worker for every item, a few at a time. The first failure stops the items that have not begun and calls
 * `onFailure` (which stops the ones on their way); it is thrown only when every worker has come to an end.
 */
async function inParallel<T>(
  items: T[],
  limit: number,
  worker: (item: T) => Promise<void>,
  onFailure: () => void,
): Promise<void> {
  const queue = [...items];
  let failure: { error: unknown } | undefined;
  const runner = async () => {
    for (let item = queue.shift(); item !== undefined; item = queue.shift()) {
      try {
        await worker(item);
      } catch (error) {
        failure ??= { error }; // the first one: the others fail because of it
        queue.length = 0;
        onFailure();
        return;
      }
    }
  };
  await Promise.all(Array.from({ length: Math.min(limit, items.length) }, runner));
  if (failure) throw failure.error;
}

function pause(milliseconds: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(resolve, milliseconds);
    signal?.addEventListener(
      "abort",
      () => {
        clearTimeout(timer);
        reject(new DOMException("aborted", "AbortError"));
      },
      { once: true },
    );
  });
}
