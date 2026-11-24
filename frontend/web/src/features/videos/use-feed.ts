import { useInfiniteQuery } from "@tanstack/react-query";

import { videoCatalogClient } from "@/api/video-catalog/client";

/** The feed, a page at a time: the cursor of a page is what the next one starts after. */
export function useFeed() {
  return useInfiniteQuery({
    queryKey: ["feed"],
    initialPageParam: undefined as string | undefined,
    queryFn: async ({ pageParam }) => {
      const { data } = await videoCatalogClient.GET("/videos", {
        params: { query: { cursor: pageParam } },
      });
      if (!data) throw new Error("the feed cannot be loaded");
      return data;
    },
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });
}
