import { describe, expect, it, vi } from "vitest";

import { useSession } from "@/features/auth/session-store";
import { authorizeRequest, manifestUrl } from "@/features/videos/hls";

describe("the requests of the player", () => {
  it("sends the access token with every request, when there is one", () => {
    const xhr = new XMLHttpRequest();
    const setHeader = vi.spyOn(xhr, "setRequestHeader").mockImplementation(() => {}); // an unopened request would refuse it

    useSession.getState().setGuest();
    authorizeRequest(xhr);
    expect(setHeader).not.toHaveBeenCalled();

    useSession.getState().setSignedIn("the-token");
    authorizeRequest(xhr);
    expect(setHeader).toHaveBeenCalledWith("Authorization", "Bearer the-token");
  });

  it("asks for the master playlist where the files of the service are", () => {
    expect(manifestUrl("processed-videos", "v1/master.m3u8")).toBe(
      "http://streaming.test/files/processed-videos/v1/master.m3u8",
    );
  });
});
