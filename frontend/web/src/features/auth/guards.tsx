import { Navigate, Outlet } from "react-router";

import { useSession } from "./session-store";

/** Renders nothing while auth has not answered yet: deciding earlier would bounce a signed-in user after a reload. */
function Guard({ allow, otherwise }: { allow: "signed-in" | "guest"; otherwise: string }) {
  const status = useSession((s) => s.status);
  if (status === "loading") return null;
  return status === allow ? <Outlet /> : <Navigate to={otherwise} replace />;
}

export const RequireUser = () => <Guard allow="signed-in" otherwise="/login" />;
export const RequireGuest = () => <Guard allow="guest" otherwise="/" />;
