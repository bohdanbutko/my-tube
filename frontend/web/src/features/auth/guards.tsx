import type { ReactNode } from "react";
import { Navigate, Outlet } from "react-router";

import { NotificationToasts } from "@/features/notifications/NotificationToasts";

import { useSession } from "./session-store";

/** Renders nothing while auth has not answered yet: deciding earlier would bounce a signed-in user after a reload. */
function Guard({
  allow,
  otherwise,
  children,
}: {
  allow: "signed-in" | "guest";
  otherwise: string;
  children?: ReactNode; // shown with the page when the guard lets the user in
}) {
  const status = useSession((s) => s.status);
  if (status === "loading") return null;
  return status === allow ? (
    <>
      <Outlet />
      {children}
    </>
  ) : (
    <Navigate to={otherwise} replace />
  );
}

export const RequireUser = () => (
  <Guard allow="signed-in" otherwise="/login">
    <NotificationToasts />
  </Guard>
);
export const RequireGuest = () => <Guard allow="guest" otherwise="/" />;
