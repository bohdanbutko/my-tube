import type { RouteObject } from "react-router";

import { AccountPage } from "@/features/account/AccountPage";
import { RequireGuest, RequireUser } from "@/features/auth/guards";
import { SignInPage } from "@/features/auth/SignInPage";
import { SignUpPage } from "@/features/auth/SignUpPage";
import { AppLayout } from "@/features/layout/AppLayout";
import { UploadPage } from "@/features/upload/UploadPage";
import { FeedPage } from "@/features/videos/FeedPage";
import { MyVideosPage } from "@/features/videos/MyVideosPage";
import { VideoPage } from "@/features/videos/VideoPage";

export const routes: RouteObject[] = [
  {
    element: <RequireGuest />,
    children: [
      { path: "/login", element: <SignInPage /> },
      { path: "/signup", element: <SignUpPage /> },
    ],
  },
  {
    element: <RequireUser />,
    children: [
      {
        element: <AppLayout />,
        children: [
          { path: "/", element: <FeedPage /> },
          { path: "/videos/:videoId", element: <VideoPage /> },
          { path: "/my-videos", element: <MyVideosPage /> },
        ],
      },
      { path: "/account", element: <AccountPage /> },
      { path: "/upload", element: <UploadPage /> },
    ],
  },
];
