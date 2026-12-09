import { delay, http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { config } from "@/config";
import { logIn, logOut, refreshSession, signUp, startSession } from "@/features/auth/session";
import { useSession } from "@/features/auth/session-store";
import { usePending } from "@/features/upload/pending-uploads";
import { queryClient } from "@/lib/query-client";

import { server } from "../../mocks/server";
import { fakeCancelUpload } from "../../mocks/uploading";

const url = (path: string) => `${config.authUrl}${path}`;
const token = (value: string) => ({ access_token: value, token_type: "Bearer", expires_in: 900 });
const credentials = { email: "ada@example.com", password: "correct horse battery" };

describe("starting the session", () => {
  it("signs in when the refresh cookie is still good", async () => {
    server.use(http.post(url("/refresh"), () => HttpResponse.json(token("from-the-cookie"))));

    await startSession();

    expect(useSession.getState()).toMatchObject({
      status: "signed-in",
      accessToken: "from-the-cookie",
    });
  });

  it("is a guest when there is no cookie or it is no longer good", async () => {
    server.use(
      http.post(url("/refresh"), () =>
        HttpResponse.json({ detail: "Invalid refresh token" }, { status: 401 }),
      ),
    );

    await startSession();

    expect(useSession.getState()).toMatchObject({ status: "guest", accessToken: null });
  });

  it("is a guest when the service cannot be reached", async () => {
    server.use(http.post(url("/refresh"), () => HttpResponse.error()));

    await startSession();

    expect(useSession.getState().status).toBe("guest");
  });

  it("asks only once when it is started twice at the same moment (React StrictMode does it)", async () => {
    let asked = 0;
    server.use(
      http.post(url("/refresh"), () => {
        asked += 1;
        return HttpResponse.json(token("t"));
      }),
    );

    await Promise.all([startSession(), startSession()]);

    expect(asked).toBe(1);
  });
});

describe("renewing the token of a user who is signed in", () => {
  beforeEach(() => useSession.getState().setSignedIn("the-old-token"));

  it.each([
    ["the network drops", () => HttpResponse.error()],
    ["auth is down", () => HttpResponse.json({}, { status: 503 })],
    ["auth says too many attempts", () => HttpResponse.json({}, { status: 429 })],
  ])("keeps the user signed in when %s: the cookie may still be good", async (_, answer) => {
    server.use(http.post(url("/refresh"), answer));

    expect(await refreshSession()).toBe(false);

    expect(useSession.getState()).toMatchObject({
      status: "signed-in",
      accessToken: "the-old-token",
    });
  });

  it("signs the user out when auth says the cookie is no good", async () => {
    server.use(http.post(url("/refresh"), () => HttpResponse.json({}, { status: 401 })));

    expect(await refreshSession()).toBe(false);

    expect(useSession.getState().status).toBe("guest");
  });
});

describe("logging in", () => {
  it("keeps the access token in memory", async () => {
    server.use(http.post(url("/login"), () => HttpResponse.json(token("fresh"))));

    const result = await logIn(credentials.email, credentials.password);

    expect(result).toEqual({ ok: true });
    expect(useSession.getState()).toMatchObject({ status: "signed-in", accessToken: "fresh" });
  });

  it("says the credentials are wrong without telling which of the two", async () => {
    server.use(
      http.post(url("/login"), () =>
        HttpResponse.json({ detail: "Invalid email or password" }, { status: 401 }),
      ),
    );

    const result = await logIn(credentials.email, "wrong password here");

    expect(result).toEqual({ ok: false, reason: "invalid-credentials" });
    expect(useSession.getState().accessToken).toBeNull();
  });

  it.each([
    { call: () => logIn("nonsense", credentials.password), path: "/login", field: "email" },
    { call: () => signUp(credentials.email, "short"), path: "/accounts", field: "password" },
  ] as const)(
    "maps the 422 of $path to the field it names ($field)",
    async ({ call, path, field }) => {
      server.use(
        http.post(url(path), () =>
          HttpResponse.json(
            { detail: [{ loc: ["body", field], msg: "what is wrong", type: "invalid" }] },
            { status: 422 },
          ),
        ),
      );

      expect(await call()).toEqual({
        ok: false,
        reason: "invalid-input",
        fields: { [field]: "what is wrong" },
      });
    },
  );

  it("says the service is unavailable when it fails", async () => {
    server.use(http.post(url("/login"), () => new HttpResponse(null, { status: 500 })));

    expect(await logIn(credentials.email, credentials.password)).toEqual({
      ok: false,
      reason: "unavailable",
    });
  });
});

describe("signing up", () => {
  it("creates the account and signs in with the same credentials", async () => {
    let loginBody: unknown;
    server.use(
      http.post(url("/accounts"), () => HttpResponse.json({ id: "0191-ada" }, { status: 201 })),
      http.post(url("/login"), async ({ request }) => {
        loginBody = await request.json();
        return HttpResponse.json(token("after-sign-up"));
      }),
    );

    const result = await signUp(credentials.email, credentials.password);

    expect(result).toEqual({ ok: true });
    expect(loginBody).toEqual(credentials);
    expect(useSession.getState().accessToken).toBe("after-sign-up");
  });

  it("says the email is taken and does not try to log in", async () => {
    let loginAsked = false;
    server.use(
      http.post(url("/accounts"), () =>
        HttpResponse.json({ detail: "The email is already registered" }, { status: 409 }),
      ),
      http.post(url("/login"), () => {
        loginAsked = true;
        return HttpResponse.json(token("x"));
      }),
    );

    const result = await signUp(credentials.email, credentials.password);

    expect(result).toEqual({ ok: false, reason: "email-taken" });
    expect(loginAsked).toBe(false);
  });
});

describe("logging out", () => {
  it("forgets the token and everything that was loaded for the user", async () => {
    useSession.getState().setSignedIn("t");
    queryClient.setQueryData(["videos"], ["private"]);
    let asked = false;
    server.use(
      http.post(url("/logout"), () => {
        asked = true;
        return new HttpResponse(null, { status: 204 });
      }),
    );

    await logOut();

    expect(asked).toBe(true);
    expect(useSession.getState()).toMatchObject({ status: "guest", accessToken: null });
    expect(queryClient.getQueryData(["videos"])).toBeUndefined();
  });

  it("forgets what the browser kept for the user", async () => {
    useSession.getState().setSignedIn("t");
    localStorage.setItem("player-preferences", '{"volume":0.5,"muted":false}');
    localStorage.setItem("upload:cats.mp4:10:0", "video-1");
    localStorage.setItem("something-else", "stays");
    usePending.setState({
      items: [
        {
          id: "p1",
          ownerId: "u1",
          title: "Cats",
          description: "",
          fileName: "cats.mp4",
          status: "interrupted",
          uploaded: 1,
          total: 10,
          startedAt: 0,
        },
      ],
    });
    server.use(http.post(url("/logout"), () => new HttpResponse(null, { status: 204 })));

    await logOut();

    expect(usePending.getState().items).toEqual([]);
    expect(localStorage.getItem("pending-uploads")).toBe("[]");
    expect(localStorage.getItem("player-preferences")).toBeNull();
    expect(localStorage.getItem("upload:cats.mp4:10:0")).toBeNull();
    expect(localStorage.getItem("something-else")).toBe("stays");
  });

  it("logs out here even when the service could not be told", async () => {
    useSession.getState().setSignedIn("t");
    server.use(http.post(url("/logout"), () => HttpResponse.error()));

    await logOut();

    expect(useSession.getState().status).toBe("guest");
  });
});

describe("logging out with uploads on their way", () => {
  const tile = (id: string, status: "interrupted" | "sent", videoId: string) => ({
    id,
    ownerId: "u1",
    title: id,
    description: "",
    fileName: `${id}.mp4`,
    status,
    uploaded: 1,
    total: 10,
    startedAt: 0,
    videoId,
  });

  beforeEach(() => {
    useSession.getState().setSignedIn("t");
    usePending.setState({
      items: [tile("p1", "interrupted", "video-1"), tile("p2", "sent", "video-2")],
    });
    server.use(http.post(url("/logout"), () => new HttpResponse(null, { status: 204 })));
  });

  it("gives up the uploads that were not sent, so they stop counting against the quota", async () => {
    const cancel = fakeCancelUpload();
    server.use(...cancel.handlers);

    await logOut();

    expect(cancel.state.cancelled).toEqual(["video-1"]); // what was sent is the service's now
    expect(cancel.state.authorizations).toEqual(["Bearer t"]);
    expect(usePending.getState().items).toEqual([]);
  });

  it("logs out all the same when the service cannot be asked", async () => {
    server.use(http.delete(`${config.videoUploadingUrl}/uploads/:id`, () => HttpResponse.error()));

    await logOut();

    expect(useSession.getState().status).toBe("guest");
  });

  it("does not wait long for a service that does not answer", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    server.use(
      http.delete(`${config.videoUploadingUrl}/uploads/:id`, async () => {
        await delay("infinite");
        return new HttpResponse(null, { status: 204 });
      }),
    );

    const done = logOut();
    await vi.advanceTimersByTimeAsync(10_000);
    await done;

    expect(useSession.getState().status).toBe("guest");
    vi.useRealTimers();
  });
});
