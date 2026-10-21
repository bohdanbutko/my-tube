import { Link } from "react-router";

import { useSession } from "@/features/auth/session-store";

export function HomePage() {
  const status = useSession((s) => s.status);
  return (
    <main className="mx-auto flex min-h-svh max-w-2xl flex-col items-start justify-center gap-4 p-8">
      <h1 className="text-3xl font-semibold">my-tube</h1>
      <p className="text-muted-foreground">A simplified YouTube clone, built as microservices.</p>
      {status === "signed-in" && (
        <>
          <p>You're signed in.</p>
          <nav className="flex gap-6">
            <Link to="/upload" className="text-primary hover:underline">
              Upload a video
            </Link>
            <Link to="/account" className="text-primary hover:underline">
              Account
            </Link>
          </nav>
        </>
      )}
      {status === "guest" && (
        <nav className="flex gap-6">
          <Link to="/login" className="text-primary hover:underline">
            Sign in
          </Link>
          <Link to="/signup" className="text-primary hover:underline">
            Create account
          </Link>
        </nav>
      )}
    </main>
  );
}
