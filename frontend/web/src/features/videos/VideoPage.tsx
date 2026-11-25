import { Link, useParams } from "react-router";

import { formatDuration } from "@/lib/format";

import { Player } from "./Player";
import { useVideo } from "./use-video";

export function VideoPage() {
  const { videoId = "" } = useParams();
  const result = useVideo(videoId);

  if (result.isPending)
    return (
      <p aria-busy="true" className="text-muted-foreground">
        Loading…
      </p>
    );
  if (result.isError)
    return (
      <p role="alert" className="text-muted-foreground">
        The video cannot be loaded now.
      </p>
    );
  if (!result.data.found)
    return <p className="text-muted-foreground">This video is not available.</p>;

  const { video } = result.data;
  return (
    <article className="flex flex-col gap-4">
      <Link to="/" className="text-sm text-primary hover:underline">
        All videos
      </Link>
      <Player
        title={video.title}
        bucket={video.playback.bucket}
        masterKey={video.playback.master_playlist_key}
        preview={video.preview}
      />
      <h1 className="text-2xl font-semibold">{video.title}</h1>
      <p className="text-sm text-muted-foreground">
        {formatDuration(video.duration_seconds)} · {new Date(video.ready_at).toLocaleDateString()}
      </p>
      <p className="whitespace-pre-line">{video.description}</p>
    </article>
  );
}
