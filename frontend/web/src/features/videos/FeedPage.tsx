import { Link } from "react-router";

import { formatDuration } from "@/lib/format";

import { Preview } from "./Preview";
import { useFeed } from "./use-feed";

export function FeedPage() {
  const feed = useFeed();
  const videos = feed.data?.pages.flatMap((page) => page.items) ?? [];

  return (
    <section className="flex flex-col gap-6">
      <h1 className="text-2xl font-semibold">Latest videos</h1>

      {feed.isError && !feed.data ? (
        <p role="alert" className="text-muted-foreground">
          The videos cannot be loaded now.{" "}
          <button
            type="button"
            onClick={() => void feed.refetch()}
            className="text-primary hover:underline"
          >
            Try again
          </button>
        </p>
      ) : feed.isPending ? (
        <p aria-busy="true" className="text-muted-foreground">
          Loading…
        </p>
      ) : videos.length === 0 ? (
        <p className="text-muted-foreground">
          No videos yet.{" "}
          <Link to="/my-videos" className="text-primary hover:underline">
            Upload the first one
          </Link>
        </p>
      ) : (
        <>
          <ul className="grid gap-x-4 gap-y-8 sm:grid-cols-2 lg:grid-cols-3">
            {videos.map((video) => (
              <li key={video.video_id}>
                <Link to={`/videos/${video.video_id}`} className="group flex flex-col gap-2">
                  <div className="relative">
                    <Preview
                      bucket={video.preview.bucket}
                      fileKey={video.preview.key}
                      title={video.title}
                    />
                    <span className="absolute right-2 bottom-2 rounded bg-black/70 px-1.5 py-0.5 text-xs text-white">
                      {formatDuration(video.duration_seconds)}
                    </span>
                  </div>
                  <span className="font-medium group-hover:underline">{video.title}</span>
                </Link>
              </li>
            ))}
          </ul>
          {feed.hasNextPage && (
            <button
              type="button"
              disabled={feed.isFetchingNextPage}
              onClick={() => void feed.fetchNextPage()}
              className="self-center rounded-xl border border-input px-6 py-2 transition-colors hover:bg-muted disabled:opacity-50"
            >
              {feed.isFetchingNextPage ? "Loading…" : "Load more"}
            </button>
          )}
        </>
      )}
    </section>
  );
}
