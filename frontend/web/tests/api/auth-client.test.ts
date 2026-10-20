import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { authClient, createAuthClient } from "@/api/auth/client";
import type { components } from "@/api/auth/schema";
import { config } from "@/config";

import { server } from "../mocks/server";

type AccessToken = components["schemas"]["AccessTokenResponse"];

describe("the client of auth", () => {
  it("logs in and gives the answer with the types of the OpenAPI file", async () => {
    // the answer of the fake service has the type of the real one, so the two cannot drift apart unnoticed
    const answer: AccessToken = { access_token: "token", token_type: "Bearer", expires_in: 900 };
    server.use(http.post(`${config.authUrl}/login`, () => HttpResponse.json(answer)));

    const { data } = await authClient.POST("/login", {
      body: { email: "ada@example.com", password: "correct horse battery" },
    });

    expect(data?.access_token).toBe("token");
    expect(data?.expires_in).toBe(900);
  });

  it("sends the cookies to auth: the refresh token travels in one", async () => {
    let credentials: RequestCredentials | undefined;
    const fetch = async (request: Request) => {
      credentials = request.credentials; // what the client hands to fetch (a fake network would rebuild the request)
      return Response.json({ access_token: "new", token_type: "Bearer", expires_in: 900 });
    };

    await createAuthClient(fetch).POST("/refresh");

    expect(credentials).toBe("include");
  });

  it("gives the status of a refusal instead of throwing", async () => {
    server.use(
      http.post(`${config.authUrl}/login`, () =>
        HttpResponse.json({ detail: "Invalid email or password" }, { status: 401 }),
      ),
    );

    const { data, response } = await authClient.POST("/login", {
      body: { email: "ada@example.com", password: "wrong password here" },
    });

    expect(data).toBeUndefined();
    expect(response.status).toBe(401);
  });
});
