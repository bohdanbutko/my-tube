import { http, HttpResponse } from "msw";
import createClient from "openapi-fetch";
import { describe, expect, it } from "vitest";

import { createSessionMiddleware } from "@/api/session-middleware";
import { config } from "@/config";
import { useSession } from "@/features/auth/session-store";

import { server } from "../mocks/server";

// a service of the application as the client sees it: two endpoints, described the way openapi-typescript does
interface paths {
  "/me": { get: { responses: { 200: { content: { "application/json": { id: string } } } } } };
  "/videos": {
    post: {
      requestBody: { content: { "application/json": { title: string } } };
      responses: { 201: { content: { "application/json": { id: string } } } };
    };
  };
}

const service = "http://service.test";
const api = () => {
  const client = createClient<paths>({ baseUrl: service });
  client.use(createSessionMiddleware());
  return client;
};
const fresh = (value: string) =>
  http.post(`${config.authUrl}/refresh`, () =>
    HttpResponse.json({ access_token: value, token_type: "Bearer", expires_in: 900 }),
  );
const seenToken = (request: Request) => request.headers.get("authorization");

describe("the session in the requests to the services", () => {
  it("sends the access token, and nothing when nobody is signed in", async () => {
    const seen: Array<string | null> = [];
    server.use(
      http.get(`${service}/me`, ({ request }) => {
        seen.push(seenToken(request));
        return HttpResponse.json({ id: "ada" });
      }),
    );

    await api().GET("/me");
    useSession.getState().setSignedIn("token-1");
    await api().GET("/me");

    expect(seen).toEqual([null, "Bearer token-1"]);
  });

  it("renews the token after a 401 and repeats the request, so the user notices nothing", async () => {
    useSession.getState().setSignedIn("expired");
    const seen: Array<string | null> = [];
    server.use(
      fresh("renewed"),
      http.get(`${service}/me`, ({ request }) => {
        seen.push(seenToken(request));
        return seenToken(request) === "Bearer renewed"
          ? HttpResponse.json({ id: "ada" })
          : HttpResponse.json({ detail: "expired" }, { status: 401 });
      }),
    );

    const { data, response } = await api().GET("/me");

    expect(response.status).toBe(200);
    expect(data).toEqual({ id: "ada" });
    expect(seen).toEqual(["Bearer expired", "Bearer renewed"]);
    expect(useSession.getState().accessToken).toBe("renewed");
  });

  it("repeats a request with a body whole", async () => {
    useSession.getState().setSignedIn("expired");
    const bodies: unknown[] = [];
    server.use(
      fresh("renewed"),
      http.post(`${service}/videos`, async ({ request }) => {
        bodies.push(await request.json());
        return seenToken(request) === "Bearer renewed"
          ? HttpResponse.json({ id: "v1" }, { status: 201 })
          : new HttpResponse(null, { status: 401 });
      }),
    );

    const { response } = await api().POST("/videos", { body: { title: "Holiday" } });

    expect(response.status).toBe(201);
    expect(bodies).toEqual([{ title: "Holiday" }, { title: "Holiday" }]);
  });

  it("renews the token once when several requests fail at the same time", async () => {
    useSession.getState().setSignedIn("expired");
    let renewed = 0;
    server.use(
      http.post(`${config.authUrl}/refresh`, async () => {
        renewed += 1;
        await new Promise((resolve) => setTimeout(resolve, 20)); // slow enough for the others to arrive
        return HttpResponse.json({
          access_token: "renewed",
          token_type: "Bearer",
          expires_in: 900,
        });
      }),
      http.get(`${service}/me`, ({ request }) =>
        seenToken(request) === "Bearer renewed"
          ? HttpResponse.json({ id: "ada" })
          : new HttpResponse(null, { status: 401 }),
      ),
    );

    const client = api();
    const answers = await Promise.all([client.GET("/me"), client.GET("/me"), client.GET("/me")]);

    expect(answers.map(({ response }) => response.status)).toEqual([200, 200, 200]);
    expect(renewed).toBe(1);
  });

  it("only repeats a request whose token was already replaced while it was on its way", async () => {
    useSession.getState().setSignedIn("old");
    let renewed = 0;
    const seen: Array<string | null> = [];
    server.use(
      http.post(`${config.authUrl}/refresh`, () => {
        renewed += 1;
        return HttpResponse.json({
          access_token: "never-asked",
          token_type: "Bearer",
          expires_in: 900,
        });
      }),
      http.get(`${service}/me`, ({ request }) => {
        seen.push(seenToken(request));
        if (seenToken(request) === "Bearer old") {
          useSession.getState().setSignedIn("newer"); // another request renewed the token meanwhile
          return new HttpResponse(null, { status: 401 });
        }
        return HttpResponse.json({ id: "ada" });
      }),
    );

    const { response } = await api().GET("/me");

    expect(response.status).toBe(200);
    expect(seen).toEqual(["Bearer old", "Bearer newer"]);
    expect(renewed).toBe(0);
  });

  it("does not try to renew the token of a visitor who is known to be a guest", async () => {
    useSession.getState().setGuest();
    let renewed = 0;
    server.use(
      http.post(`${config.authUrl}/refresh`, () => {
        renewed += 1;
        return HttpResponse.json({ access_token: "t", token_type: "Bearer", expires_in: 900 });
      }),
      http.get(`${service}/me`, () => new HttpResponse(null, { status: 401 })),
    );

    const { response } = await api().GET("/me");

    expect(response.status).toBe(401);
    expect(renewed).toBe(0);
  });

  it("gives the 401 back and signs out when the token cannot be renewed", async () => {
    useSession.getState().setSignedIn("expired");
    server.use(
      http.post(`${config.authUrl}/refresh`, () =>
        HttpResponse.json({ detail: "Invalid refresh token" }, { status: 401 }),
      ),
      http.get(`${service}/me`, () => new HttpResponse(null, { status: 401 })),
    );

    const { response } = await api().GET("/me");

    expect(response.status).toBe(401);
    expect(useSession.getState()).toMatchObject({ status: "guest", accessToken: null });
  });

  it("does not go round in circles when the service refuses even a renewed token", async () => {
    useSession.getState().setSignedIn("expired");
    let renewed = 0;
    let asked = 0;
    server.use(
      http.post(`${config.authUrl}/refresh`, () => {
        renewed += 1;
        return HttpResponse.json({
          access_token: "renewed",
          token_type: "Bearer",
          expires_in: 900,
        });
      }),
      http.get(`${service}/me`, () => {
        asked += 1;
        return new HttpResponse(null, { status: 401 });
      }),
    );

    const { response } = await api().GET("/me");

    expect(response.status).toBe(401);
    expect({ renewed, asked }).toEqual({ renewed: 1, asked: 2 });
  });
});
