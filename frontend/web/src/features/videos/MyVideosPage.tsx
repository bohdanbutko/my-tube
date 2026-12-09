import { Plus } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router";

import type { components } from "@/api/video-catalog/schema";
import { useSession } from "@/features/auth/session-store";
import { userIdOf } from "@/features/auth/user-id";
import { usePending } from "@/features/upload/pending-uploads";
import { UploadDialog, type Details } from "@/features/upload/UploadDialog";
import { formatDuration } from "@/lib/format";

import { PendingTile } from "./PendingTile";
import { Preview } from "./Preview";
import { retryProcessing, useRetries } from "./retries";
import { useMyVideos } from "./use-my-videos";

type MyVideo = components["schemas"]["MyVideoResponse"];

const FAILURES: Record<string, string> = {
  not_a_video: "The file is not a video.",
  transcoding_failed: "The video could not be converted.",
  too_long: "The video is too long.",
  too_large: "The picture of the video is too large.",
  source_missing: "The uploaded file was lost.",
  retries_exhausted: "Processing kept failing.",
};

const STATUS = {
  uploaded: "Processing",
  ready: "Ready",
  failed: "Failed",
} as const;

function Card({
  video,
  onUploadAgain,
}: {
  video: MyVideo;
  onUploadAgain: () => void;
}) {
  // Asked for again: the list may still say `failed` for a moment, and the card says what is going on.
  const retrying = useRetries((state) => video.video_id in state.stages);
  const [refused, setRefused] = useState(false);
  const failed = video.status === "failed" && !retrying;
  const body = (
    <>
      <div className="relative">
        {video.preview ? (
          <Preview
            bucket={video.preview.bucket}
            fileKey={video.preview.key}
            title={video.title}
          />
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
      <span className="text-sm text-muted-foreground">
        {retrying ? STATUS.uploaded : STATUS[video.status]}
      </span>
      {failed && (
        <span className="text-sm text-muted-foreground">
          {FAILURES[video.failure_reason ?? ""] ?? "Processing failed."}
        </span>
      )}
      {failed && video.retryable && (
        <button
          type="button"
          onClick={() =>
            void retryProcessing(video.video_id).then((taken) =>
              setRefused(!taken),
            )
          }
          className="self-start text-sm text-primary hover:underline"
        >
          Process again
        </button>
      )}
      {refused && failed && (
        <span role="alert" className="text-sm text-destructive">
          The video could not be asked to be processed again now.
        </span>
      )}
      {failed && (
        <button
          type="button"
          onClick={onUploadAgain}
          className="self-start text-sm text-primary hover:underline"
        >
          Upload again
        </button>
      )}
    </>
  );
  // Only a ready video has a page: the catalog answers 404 for the others.
  return video.status === "ready" ? (
    <Link
      to={`/videos/${video.video_id}`}
      className="flex flex-col gap-2 hover:underline"
    >
      {body}
    </Link>
  ) : (
    <div className="flex flex-col gap-2">{body}</div>
  );
}

export function MyVideosPage() {
  const my = useMyVideos();
  const videos = my.data?.pages.flatMap((page) => page.items) ?? [];
  const [dialog, setDialog] = useState<Details | "new" | null>(null);
  const owner = userIdOf(useSession((state) => state.accessToken));
  const pending = usePending((state) => state.items).filter(
    (item) => item.ownerId === owner,
  );
  const reconcile = usePending((state) => state.reconcile);
  const reconcileRetries = useRetries((state) => state.reconcile);

  useEffect(() => {
    const listed = my.data?.pages.flatMap((page) => page.items) ?? [];
    reconcile(new Set(listed.map((video) => video.video_id)));
    reconcileRetries(listed);
  }, [my.data, reconcile, reconcileRetries]);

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
      ) : (
        <>
          <ul className="grid gap-x-4 gap-y-8 sm:grid-cols-2 lg:grid-cols-3">
            <li>
              <button
                type="button"
                aria-label="Upload a video"
                onClick={() => setDialog("new")}
                className="flex aspect-video w-full items-center justify-center rounded-xl border border-dashed border-input transition-colors hover:bg-muted"
              >
                <Plus className="size-10 text-muted-foreground" aria-hidden />
              </button>
            </li>
            {pending.map((item) => (
              <li key={item.id}>
                <PendingTile item={item} />
              </li>
            ))}
            {videos.map((video) => (
              <li key={video.video_id}>
                <Card
                  video={video}
                  onUploadAgain={() =>
                    setDialog({ title: video.title, description: "" })
                  }
                />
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
      {dialog && (
        <UploadDialog
          initial={dialog === "new" ? undefined : dialog}
          onClose={() => setDialog(null)}
        />
      )}
    </section>
  );
}
