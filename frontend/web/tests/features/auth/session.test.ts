import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { config } from "@/config";
import { logIn, logOut, signUp, startSession } from "@/features/auth/session";
import { useSession } from "@/features/auth/session-store";
import { queryClient } from "@/lib/query-client";

import { server } from "../../mocks/server";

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

  it("maps the 422 of the service to the field it names", async () => {
    server.use(
      http.post(url("/login"), () =>
        HttpResponse.json(
          {
            detail: [
              { loc: ["body", "email"], msg: "not a valid email address", type: "invalid_email" },
            ],
          },
          { status: 422 },
        ),
      ),
    );

    const result = await logIn("nonsense", credentials.password);

    expect(result).toEqual({
      ok: false,
      reason: "invalid-input",
      fields: { email: "not a valid email address" },
    });
  });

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

  it("maps the 422 for a password that is too short to the password field", async () => {
    server.use(
      http.post(url("/accounts"), () =>
        HttpResponse.json(
          {
            detail: [
              {
                loc: ["body", "password"],
                msg: "a password has 8 to 128 characters",
                type: "invalid_password",
              },
            ],
          },
          { status: 422 },
        ),
      ),
    );

    const result = await signUp(credentials.email, "short");

    expect(result).toEqual({
      ok: false,
      reason: "invalid-input",
      fields: { password: "a password has 8 to 128 characters" },
    });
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

  it("logs out here even when the service could not be told", async () => {
    useSession.getState().setSignedIn("t");
    server.use(http.post(url("/logout"), () => HttpResponse.error()));

    await logOut();

    expect(useSession.getState().status).toBe("guest");
  });
});
