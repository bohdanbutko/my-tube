import { cn } from "cn";

import { useFileUrl } from "@/features/videos/use-file-url";

import type { Profile } from "./profile";

function Picture({ bucket, fileKey }: { bucket: string; fileKey: string }) {
  const url = useFileUrl(bucket, fileKey);
  return url ? <img src={url} alt="" className="size-full object-cover" /> : null;
}

/** The round picture of a user; the first letter of the name stays while the picture comes or when there is none. */
export function Avatar({ profile, className }: { profile?: Profile | null; className?: string }) {
  return (
    <span
      className={cn(
        "relative flex size-8 shrink-0 items-center justify-center overflow-hidden rounded-full bg-muted text-sm font-medium text-muted-foreground",
        className,
      )}
    >
      {profile?.display_name.charAt(0).toUpperCase()}
      {profile?.avatar && (
        <span className="absolute inset-0 bg-background">
          <Picture bucket={profile.avatar.bucket} fileKey={profile.avatar.key} />
        </span>
      )}
    </span>
  );
}
