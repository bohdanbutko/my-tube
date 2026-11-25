import { Link, Outlet } from "react-router";

/** The frame of the pages where a signed-in user watches: the name, and the way to upload and to the account. */
export function AppLayout() {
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
          <Link to="/upload" className="text-primary hover:underline">
            Upload
          </Link>
          <Link to="/account" className="text-primary hover:underline">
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
