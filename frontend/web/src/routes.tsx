import type { RouteObject } from "react-router";

import { AccountPage } from "@/features/account/AccountPage";
import { RequireGuest, RequireUser } from "@/features/auth/guards";
import { SignInPage } from "@/features/auth/SignInPage";
import { SignUpPage } from "@/features/auth/SignUpPage";
import { HomePage } from "@/features/home/HomePage";

export const routes: RouteObject[] = [
  { path: "/", element: <HomePage /> },
  {
    element: <RequireGuest />,
    children: [
      { path: "/login", element: <SignInPage /> },
      { path: "/signup", element: <SignUpPage /> },
    ],
  },
  { element: <RequireUser />, children: [{ path: "/account", element: <AccountPage /> }] },
];
