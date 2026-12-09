import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { config } from "@/config";
import { useSession } from "@/features/auth/session-store";
import { discardUpload, uploadVideo } from "@/features/upload/upload";

import { server } from "../../mocks/server";
import { fakeCancelUpload, fakeUploading } from "../../mocks/uploading";

// 10 bytes in parts of 4: 4 + 4 + 2
const file = () =>
  new File([new Uint8Array([1, 2, 3, 4, 5, 6, 7, 8, 9, 10])], "cats.mp4", {
    type: "video/mp4",
    lastModified: 0,
  });
const video = { title: "Cats on a roof", description: "Two cats" };
const quickly = { retryDelay: 0 };

beforeEach(() => {
  localStorage.clear();
  useSession.getState().setSignedIn("the-token");
});

describe("uploading a video", () => {
  it("sends the file in the parts the service chose, each of exactly its length, and then confirms", async () => {
    const { handlers, state } = fakeUploading({ partSize: 4 });
    server.use(...handlers);
    const progress: number[] = [];

    const result = await uploadVideo({
      file: file(),
      ...video,
      ...quickly,
      onProgress: (uploaded) => progress.push(uploaded),
    });

    expect(result).toEqual({ ok: true, videoId: "video-1" });
    expect(state.puts.map((put) => put.length).sort((a, b) => a - b)).toEqual([2, 4, 4]);
    expect(state.completed).toBe(1);
    expect(progress.at(-1)).toBe(10);
    expect(progress).toEqual([...progress].sort((a, b) => a - b)); // never goes back
  });

  it("does not hand the access token to the storage", async () => {
    const { handlers, state } = fakeUploading({ partSize: 4 });
    server.use(...handlers);

    await uploadVideo({ file: file(), ...video, ...quickly });

    expect(state.storageAuthorization).toEqual([null, null, null]); // the URL is the credential, not the token
  });

  it("sends only a few parts at the same moment", async () => {
    const { handlers, state } = fakeUploading({ partSize: 1 }); // ten parts
    server.use(...handlers);

    await uploadVideo({ file: file(), ...video, ...quickly, concurrency: 3 });

    expect(state.maxInFlight).toBe(3);
  });

  it("sends a part again when the storage failed it, and goes on", async () => {
    const { handlers, state } = fakeUploading({
      partSize: 4,
      storageStatus: (number, attempt) => (number === 2 && attempt === 1 ? 500 : undefined),
    });
    server.use(...handlers);

    const result = await uploadVideo({ file: file(), ...video, ...quickly });

    expect(result.ok).toBe(true);
    expect(state.attempts.get(2)).toBe(2);
  });

  it("asks for a new URL when the storage refused the one it had (it has expired)", async () => {
    const { handlers, state } = fakeUploading({
      partSize: 4,
      storageStatus: (number, attempt) => (number === 3 && attempt === 1 ? 403 : undefined),
    });
    server.use(...handlers);

    const result = await uploadVideo({ file: file(), ...video, ...quickly });

    expect(result.ok).toBe(true);
    expect(state.signedFor.filter((number) => number === 3)).toHaveLength(2);
  });

  it("gives up on a part after a few tries, says so, and keeps what was sent", async () => {
    const { handlers, state } = fakeUploading({
      partSize: 4,
      storageStatus: (number) => (number === 2 ? 500 : undefined),
    });
    server.use(...handlers);

    const result = await uploadVideo({ file: file(), ...video, ...quickly });

    expect(result).toEqual({ ok: false, reason: "interrupted" });
    expect(state.attempts.get(2)).toBe(3);
    expect([...state.uploaded.keys()].sort((a, b) => a - b)).toEqual([1, 3]);
    expect(state.completed).toBe(0);
  });

  it("stops the parts that are still on their way when one part has failed, and returns only then", async () => {
    let release = () => {};
    const until = new Promise<void>((resolve) => (release = resolve));
    const { handlers, idle } = fakeUploading({
      partSize: 4,
      hold: { numbers: [1, 3], until }, // two parts are on their way ...
      storageStatus: (number) => (number === 2 ? 403 : undefined), // ... when the third one runs out of tries
    });
    server.use(...handlers);
    const abort = vi.spyOn(XMLHttpRequest.prototype, "abort");

    const result = await uploadVideo({ file: file(), ...video, ...quickly });
    release();
    await idle();

    expect(result).toEqual({ ok: false, reason: "interrupted" });
    expect(abort).toHaveBeenCalledTimes(2); // not left to go on in the background
  });

  it("continues an interrupted upload with the parts that are missing, not from the start", async () => {
    let broken = true;
    const { handlers, state } = fakeUploading({
      partSize: 4,
      storageStatus: (number) => (broken && number === 2 ? 500 : undefined),
    });
    server.use(...handlers);
    await uploadVideo({ file: file(), ...video, ...quickly }); // part 2 fails
    broken = false;
    state.puts.length = 0;

    const result = await uploadVideo({ file: file(), ...video, ...quickly }); // the same file, later (even after a reload)

    expect(result).toEqual({ ok: true, videoId: "video-1" });
    expect(state.started).toBe(1); // not started again
    expect(state.puts.map((put) => put.length)).toEqual([4]); // only part 2
  });

  it("starts again when the service no longer knows the upload it remembered", async () => {
    localStorage.setItem("upload:cats.mp4:10:0", "an-upload-that-expired");
    const { handlers, state } = fakeUploading({ partSize: 4 });
    server.use(...handlers);

    const result = await uploadVideo({ file: file(), ...video, ...quickly });

    expect(result).toEqual({ ok: true, videoId: "video-1" });
    expect(state.started).toBe(1);
  });

  it("sends the parts the confirmation says are missing and confirms again", async () => {
    const { handlers, state } = fakeUploading({ partSize: 4, forgetOnComplete: [2] });
    server.use(...handlers);

    const result = await uploadVideo({ file: file(), ...video, ...quickly });

    expect(result.ok).toBe(true);
    expect(state.attempts.get(2)).toBe(2);
    expect(state.completed).toBe(1);
  });

  it("does not send the same parts for ever when the service keeps saying they are missing", async () => {
    const { handlers, state } = fakeUploading({
      partSize: 4,
      forgetOnComplete: [2],
      keepForgetting: true,
    });
    server.use(...handlers);

    const result = await uploadVideo({ file: file(), ...video, ...quickly });

    expect(result).toEqual({ ok: false, reason: "interrupted" });
    expect(state.attempts.get(2)).toBe(3); // sent, and sent again after each of the two 409s
  });

  it("forgets the upload once it is confirmed, so the same file can be uploaded as a new video", async () => {
    const { handlers, state } = fakeUploading({ partSize: 4 });
    server.use(...handlers);
    await uploadVideo({ file: file(), ...video, ...quickly });

    await uploadVideo({ file: file(), ...video, ...quickly });

    expect(state.started).toBe(2);
  });

  it("names the field the service refused", async () => {
    const { handlers } = fakeUploading({ partSize: 4 });
    server.use(...handlers);

    const result = await uploadVideo({ file: file(), title: " ", description: "", ...quickly });

    expect(result).toEqual({
      ok: false,
      reason: "invalid-input",
      fields: { title: "a title has 1 to 100 characters" },
    });
  });

  it("says so when the account has used what it may ask, and does not go on as if the net had dropped", async () => {
    server.use(...fakeUploading({ partSize: 4, tooManyUploads: true }).handlers);

    const result = await uploadVideo({ file: file(), ...video, ...quickly });

    expect(result).toEqual({ ok: false, reason: "too-many" });
  });

  it("stops when it is cancelled, and the upload can be continued later", async () => {
    let release = () => {};
    const until = new Promise<void>((resolve) => (release = resolve));
    const { handlers, state, idle } = fakeUploading({ partSize: 4, hold: { numbers: [2], until } });
    server.use(...handlers);
    const controller = new AbortController();

    const running = uploadVideo({ file: file(), ...video, ...quickly, signal: controller.signal });
    await expect.poll(() => state.attempts.get(2)).toBe(1); // part 2 is on its way
    controller.abort();
    const result = await running;
    release();
    await idle();

    expect(result).toEqual({ ok: false, reason: "cancelled" });
    expect(localStorage.getItem("upload:cats.mp4:10:0")).toBe("video-1");
  });
});

describe("telling which upload it is", () => {
  it("names the upload as soon as it is started, before the first part goes", async () => {
    const { handlers, state } = fakeUploading({ partSize: 4 });
    server.use(...handlers);
    const told: { id: string; puts: number }[] = [];

    await uploadVideo({
      file: file(),
      ...video,
      ...quickly,
      onStarted: (id) => told.push({ id, puts: state.puts.length }),
    });

    expect(told).toEqual([{ id: "video-1", puts: 0 }]);
  });
});

describe("giving up an upload", () => {
  it.each([204, 404, 409, 503])(
    "asks the service to drop it and forgets the file, whatever the answer (%i)",
    async (status) => {
      const { state, handlers } = fakeCancelUpload(status);
      server.use(...handlers);
      localStorage.setItem("upload:cats.mp4:10:0", "video-1");

      await discardUpload("video-1", file());

      expect(state.cancelled).toEqual(["video-1"]);
      expect(state.authorizations).toEqual(["Bearer the-token"]);
      expect(localStorage.getItem("upload:cats.mp4:10:0")).toBeNull();
    },
  );

  it("does not fail when the service cannot be reached", async () => {
    server.use(http.delete(`${config.videoUploadingUrl}/uploads/:id`, () => HttpResponse.error()));
    localStorage.setItem("upload:cats.mp4:10:0", "video-1");

    await expect(discardUpload("video-1", file())).resolves.toBeUndefined();

    expect(localStorage.getItem("upload:cats.mp4:10:0")).toBeNull();
  });
});
