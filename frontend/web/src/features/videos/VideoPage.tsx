import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router";

import { useSession } from "@/features/auth/session-store";
import { userIdOf } from "@/features/auth/user-id";
import { Avatar } from "@/features/profile/Avatar";
import { useProfile } from "@/features/profile/use-profile";
import { formatDuration } from "@/lib/format";

import { EditDetails } from "./EditDetails";
import { Player } from "./Player";
import { useVideo } from "./use-video";

export function VideoPage() {
  const { videoId = "" } = useParams();
  const result = useVideo(videoId);
  const queryClient = useQueryClient();
  const user = useSession((state) => userIdOf(state.accessToken));
  const [editing, setEditing] = useState(false);
  const author = useProfile(result.data?.found ? result.data.video.author_id : null);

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
      {editing ? (
        <EditDetails
          videoId={video.video_id}
          title={video.title}
          description={video.description}
          onCancel={() => setEditing(false)}
          onSaved={() => {
            setEditing(false);
            // what shows the text is read again: this page, the feed, and "my videos"
            void queryClient.invalidateQueries({ queryKey: ["video", videoId] });
            void queryClient.invalidateQueries({ queryKey: ["feed"] });
            void queryClient.invalidateQueries({ queryKey: ["my-videos"] });
          }}
        />
      ) : (
        <>
          <div className="flex items-start justify-between gap-4">
            <h1 className="text-2xl font-semibold">{video.title}</h1>
            {user === video.author_id && (
              <button
                type="button"
                onClick={() => setEditing(true)}
                className="shrink-0 rounded-full border border-input px-4 py-1.5 text-sm transition-colors hover:bg-muted"
              >
                Edit
              </button>
            )}
          </div>
          {author.data && (
            <p className="flex items-center gap-2 text-sm font-medium">
              <Avatar profile={author.data} />
              {author.data.display_name}
            </p>
          )}
          <p className="text-sm text-muted-foreground">
            {formatDuration(video.duration_seconds)} ·{" "}
            {new Date(video.ready_at).toLocaleDateString()}
          </p>
          <p className="whitespace-pre-line">{video.description}</p>
        </>
      )}
    </article>
  );
}
