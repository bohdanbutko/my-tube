import { useQuery } from "@tanstack/react-query";

import { videoCatalogClient } from "@/api/video-catalog/client";

export type VideoResult =
  | { found: true; video: NonNullable<Awaited<ReturnType<typeof load>>["data"]> }
  | { found: false };

async function load(videoId: string) {
  return videoCatalogClient.GET("/videos/{video_id}", { params: { path: { video_id: videoId } } });
}

/** The page of a video. A video that is not there (or not ready: the catalog does not tell which) is `found: false`. */
export function useVideo(videoId: string) {
  return useQuery({
    queryKey: ["video", videoId],
    queryFn: async (): Promise<VideoResult> => {
      const { data, response } = await load(videoId);
      if (data) return { found: true, video: data };
      if (response.status === 404) return { found: false };
      throw new Error("the video cannot be loaded");
    },
  });
}
