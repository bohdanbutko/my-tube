import { Link } from "react-router";

import type { components } from "@/api/video-catalog/schema";
import { formatDuration } from "@/lib/format";

import { Preview } from "./Preview";
import { useMyVideos } from "./use-my-videos";

type MyVideo = components["schemas"]["MyVideoResponse"];

const FAILURES: Record<string, string> = {
  not_a_video: "The file is not a video.",
  transcoding_failed: "The video could not be converted.",
  too_long: "The video is too long.",
  source_missing: "The uploaded file was lost.",
  retries_exhausted: "Processing kept failing.",
};

const STATUS = { uploaded: "Processing", ready: "Ready", failed: "Failed" } as const;

function Card({ video }: { video: MyVideo }) {
  const body = (
    <>
      <div className="relative">
        {video.preview ? (
          <Preview bucket={video.preview.bucket} fileKey={video.preview.key} title={video.title} />
        ) : (
          <div className="aspect-video rounded-xl bg-muted" />
        )}
        {video.duration_seconds !== null && (
          <span className="absolute right-2 bottom-2 rounded bg-black/70 px-1.5 py-0.5 text-xs text-white">
            {formatDuration(video.duration_seconds)}
          </span>
        )}
      </div>
      <span className="font-medium">{video.title}</span>
      <span className="text-sm text-muted-foreground">{STATUS[video.status]}</span>
      {video.status === "failed" && (
        <span className="text-sm text-muted-foreground">
          {FAILURES[video.failure_reason ?? ""] ?? "Processing failed."}
        </span>
      )}
    </>
  );
  // Only a ready video has a page: the catalog answers 404 for the others.
  return video.status === "ready" ? (
    <Link to={`/videos/${video.video_id}`} className="flex flex-col gap-2 hover:underline">
      {body}
    </Link>
  ) : (
    <div className="flex flex-col gap-2">{body}</div>
  );
}

export function MyVideosPage() {
  const my = useMyVideos();
  const videos = my.data?.pages.flatMap((page) => page.items) ?? [];

  return (
    <section className="flex flex-col gap-6">
      <h1 className="text-2xl font-semibold">My videos</h1>

      {my.isError && !my.data ? (
        <p role="alert" className="text-muted-foreground">
          Your videos cannot be loaded now.{" "}
          <button
            type="button"
            onClick={() => void my.refetch()}
            className="text-primary hover:underline"
          >
            Try again
          </button>
        </p>
      ) : my.isPending ? (
        <p aria-busy="true" className="text-muted-foreground">
          Loading…
        </p>
      ) : videos.length === 0 ? (
        <p className="text-muted-foreground">
          You have not uploaded anything yet.{" "}
          <Link to="/upload" className="text-primary hover:underline">
            Upload a video
          </Link>
        </p>
      ) : (
        <>
          <ul className="grid gap-x-4 gap-y-8 sm:grid-cols-2 lg:grid-cols-3">
            {videos.map((video) => (
              <li key={video.video_id}>
                <Card video={video} />
              </li>
            ))}
          </ul>
          {my.hasNextPage && (
            <button
              type="button"
              disabled={my.isFetchingNextPage}
              onClick={() => void my.fetchNextPage()}
              className="self-center rounded-xl border border-input px-6 py-2 transition-colors hover:bg-muted disabled:opacity-50"
            >
              {my.isFetchingNextPage ? "Loading…" : "Load more"}
            </button>
          )}
        </>
      )}
    </section>
  );
}
