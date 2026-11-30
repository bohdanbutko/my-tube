import { useInfiniteQuery } from "@tanstack/react-query";

import { accountVideoCatalogClient } from "@/api/video-catalog/client";
import type { components } from "@/api/video-catalog/schema";
import { usePending } from "@/features/upload/pending-uploads";

import { useRetries } from "./retries";

export const CATALOG_POLL_MS = 3000;

type MyVideo = components["schemas"]["MyVideoResponse"];

/** How many times an empty list is asked again: a video that was just uploaded reaches the catalog by an event. */
export const EMPTY_LIST_POLLS = 10;

/**
 * How long to wait before asking again, given what the list holds and how many times it was asked: while an uploaded
 * video is not in the list yet (`waiting`) and for a while when the list is empty, because a video reaches the catalog
 * by an event and nothing tells the page of it. A video that is processing is not asked about: the notifications tell
 * when it is ready or failed.
 */
export function pollInterval(items: MyVideo[], asked: number, waiting = false): number | false {
  const waitingForTheFirst = items.length === 0 && asked < EMPTY_LIST_POLLS;
  return waiting || waitingForTheFirst ? CATALOG_POLL_MS : false;
}

/** The videos of the signed-in user in any status, a page at a time, kept up to date by the notifications. */
export function useMyVideos() {
  return useInfiniteQuery({
    queryKey: ["my-videos"],
    initialPageParam: undefined as string | undefined,
    queryFn: async ({ pageParam }) => {
      const { data } = await accountVideoCatalogClient.GET("/me/videos", {
        params: { query: { cursor: pageParam } },
      });
      if (!data) throw new Error("my videos cannot be loaded");
      return data;
    },
    getNextPageParam: (last) => last.next_cursor ?? undefined,
    refetchInterval: (query) =>
      pollInterval(
        query.state.data?.pages.flatMap((page) => page.items) ?? [],
        query.state.dataUpdateCount,
        usePending.getState().items.some((item) => item.status === "sent") ||
          Object.keys(useRetries.getState().stages).length > 0,
      ),
  });
}
