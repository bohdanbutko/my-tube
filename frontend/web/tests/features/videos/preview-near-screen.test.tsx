import { QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { useSession } from "@/features/auth/session-store";
import { Preview } from "@/features/videos/Preview";
import { queryClient } from "@/lib/query-client";

import { fakeStreaming } from "../../mocks/catalog";
import { server } from "../../mocks/server";

let come: () => void;

beforeEach(() => {
  useSession.getState().setSignedIn("the-token");
  queryClient.clear();
  vi.stubGlobal(
    "IntersectionObserver",
    class {
      constructor(callback: (entries: { isIntersecting: boolean }[]) => void) {
        come = () => callback([{ isIntersecting: true }]);
      }
      observe() {}
      disconnect() {}
    },
  );
});
afterEach(() => vi.unstubAllGlobals());

describe("a preview", () => {
  it("is fetched when its card comes near the screen, not before", async () => {
    const streaming = fakeStreaming();
    server.use(...streaming.handlers);
    render(
      <QueryClientProvider client={queryClient}>
        <Preview bucket="processed-videos" fileKey="1/preview.jpg" title="Cats" />
      </QueryClientProvider>,
    );
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
    expect(streaming.state.keys).toHaveLength(0);

    act(() => come());

    expect(await screen.findByRole("img", { name: "Preview of Cats" })).toBeInTheDocument();
    expect(streaming.state.keys).toHaveLength(1);
  });
});
