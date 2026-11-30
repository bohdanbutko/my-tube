import { create } from "zustand";

import { videoUploadingClient } from "@/api/video-uploading/client";
import { queryClient } from "@/lib/query-client";

/**
 * `asked`: the service has taken the request, and the list may still say `failed` (the catalog reads the request a
 * moment later). `processing`: the list has said `uploaded`, so the next answer other than that is the result.
 */
type Stage = "asked" | "processing";

const GIVE_UP_AFTER_MS = 10 * 60 * 1000; // a result that never comes must not keep the card "processing" for good

interface RetriesState {
  stages: Record<string, { stage: Stage; at: number }>;
  asked: (videoId: string) => void;
  reconcile: (videos: { video_id: string; status: "uploaded" | "ready" | "failed" }[]) => void;
}

/** The videos whose processing the author has asked for again, until the list shows how it ended. In memory only. */
export const useRetries = create<RetriesState>()((set) => ({
  stages: {},
  asked: (videoId) =>
    set((state) => ({
      stages: { ...state.stages, [videoId]: { stage: "asked", at: Date.now() } },
    })),
  reconcile: (videos) =>
    set((state) => {
      const status = new Map(videos.map((video) => [video.video_id, video.status]));
      const stages: RetriesState["stages"] = {};
      for (const [id, entry] of Object.entries(state.stages)) {
        const now = status.get(id);
        const over =
          Date.now() - entry.at > GIVE_UP_AFTER_MS ||
          now === "ready" ||
          (entry.stage === "processing" && now === "failed");
        if (over) continue;
        stages[id] =
          entry.stage === "asked" && now === "uploaded" ? { ...entry, stage: "processing" } : entry;
      }
      return { stages };
    }),
}));

/** Asks for the processing of a failed video again; true when the service took the request. */
export async function retryProcessing(videoId: string): Promise<boolean> {
  try {
    const { response } = await videoUploadingClient.POST("/uploads/{video_id}/retry", {
      params: { path: { video_id: videoId } },
    });
    if (!response.ok) return false;
  } catch {
    return false; // the request did not get through at all (the network, a service that is down)
  }
  useRetries.getState().asked(videoId);
  void queryClient.invalidateQueries({ queryKey: ["my-videos"] });
  return true;
}
