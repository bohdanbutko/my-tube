import { beforeEach, describe, expect, it } from "vitest";

import { useSession } from "@/features/auth/session-store";
import { KEEP_FOR_MS, usePending, type Pending } from "@/features/upload/pending-uploads";

import { server } from "../../mocks/server";
import { fakeCancelUpload } from "../../mocks/uploading";

const tile = (status: Pending["status"], videoId?: string): Pending => ({
  id: "p1",
  ownerId: "u1",
  title: "Cats",
  description: "",
  fileName: "cats.mp4",
  status,
  uploaded: 1,
  total: 10,
  startedAt: 0,
  videoId,
});

beforeEach(() => {
  localStorage.clear();
  useSession.getState().setSignedIn("the-token");
});

describe("removing a tile", () => {
  it.each(["uploading", "interrupted"] as const)(
    "gives up the upload of a %s tile on the service, as it was not sent",
    async (status) => {
      const { state, handlers } = fakeCancelUpload();
      server.use(...handlers);
      usePending.setState({ items: [tile(status, "video-1")] });

      usePending.getState().remove("p1");

      await expect.poll(() => state.cancelled).toEqual(["video-1"]);
      expect(usePending.getState().items).toEqual([]);
    },
  );

  it.each(["sent", "refused"] as const)(
    "leaves a %s tile's upload alone: the service has it, or never had it",
    async (status) => {
      const { state, handlers } = fakeCancelUpload();
      server.use(...handlers);
      usePending.setState({ items: [tile(status, "video-1")] });

      usePending.getState().remove("p1");
      await new Promise((resolve) => setTimeout(resolve, 20));

      expect(state.cancelled).toEqual([]);
      expect(usePending.getState().items).toEqual([]);
    },
  );

  it("has nothing to give up for a tile whose upload did not start", async () => {
    const { state, handlers } = fakeCancelUpload();
    server.use(...handlers);
    usePending.setState({ items: [tile("interrupted")] });

    usePending.getState().remove("p1");
    await new Promise((resolve) => setTimeout(resolve, 20));

    expect(state.cancelled).toEqual([]);
  });
});

describe("dropping the tiles that are a day old", () => {
  it("gives up the uploads that were not sent, and only those", async () => {
    const { state, handlers } = fakeCancelUpload();
    server.use(...handlers);
    usePending.setState({
      items: [
        tile("interrupted", "video-1"),
        { ...tile("sent", "video-2"), id: "p2" },
        { ...tile("refused"), id: "p3" },
      ],
    });

    usePending.getState().reconcile(new Set(), KEEP_FOR_MS + 1);

    await expect.poll(() => state.cancelled).toEqual(["video-1"]); // the others are the service's, or never were
    expect(usePending.getState().items).toEqual([]);
  });
});
