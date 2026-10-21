import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { videoUploadingClient } from "@/api/video-uploading/client";
import type { components } from "@/api/video-uploading/schema";
import { config } from "@/config";
import { useSession } from "@/features/auth/session-store";

import { server } from "../mocks/server";

type UploadStarted = components["schemas"]["UploadStarted"];

describe("the client of video-uploading", () => {
  it("sends the access token of the signed-in user and gives the answer with the types of the OpenAPI file", async () => {
    useSession.getState().setSignedIn("the-token");
    let authorization: string | null = null;
    // the answer of the fake service has the type of the real one, so the two cannot drift apart unnoticed
    const answer: UploadStarted = { video_id: "01a15e7f", part_size: 16777216, parts_count: 2 };
    server.use(
      http.post(`${config.videoUploadingUrl}/uploads`, ({ request }) => {
        authorization = request.headers.get("Authorization");
        return HttpResponse.json(answer, { status: 201 });
      }),
    );

    const { data } = await videoUploadingClient.POST("/uploads", {
      body: { title: "Cats", description: "", content_type: "video/mp4", size: 20000000 },
    });

    expect(authorization).toBe("Bearer the-token");
    expect(data?.parts_count).toBe(2);
  });
});
