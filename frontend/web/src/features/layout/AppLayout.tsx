import { Link, Outlet } from "react-router";

import { useSession } from "@/features/auth/session-store";
import { userIdOf } from "@/features/auth/user-id";
import { Avatar } from "@/features/profile/Avatar";
import { useProfile } from "@/features/profile/use-profile";
import { useWarnWhileUploading } from "@/features/upload/use-warn-while-uploading";

/** The frame of the pages where a signed-in user watches: the name, and the way to my videos and to the account. */
export function AppLayout() {
  useWarnWhileUploading();
  const profile = useProfile(useSession((state) => userIdOf(state.accessToken)));
  return (
    <div className="mx-auto flex min-h-svh max-w-5xl flex-col gap-8 p-6">
      <header className="flex items-center justify-between">
        <Link to="/" className="text-xl font-semibold">
          my-tube
        </Link>
        <nav className="flex gap-6">
          <Link to="/my-videos" className="text-primary hover:underline">
            My videos
          </Link>
          <Link to="/account" className="flex items-center gap-2 text-primary hover:underline">
            <Avatar profile={profile.data} className="size-6 text-xs" />
            Account
          </Link>
        </nav>
      </header>
      <main>
        <Outlet />
      </main>
    </div>
  );
}
