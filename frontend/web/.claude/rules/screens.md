---
paths:
  - "src/features/auth/*Page.tsx"
  - "src/features/auth/Floating*.tsx"
  - "src/features/auth/SubmitButton.tsx"
  - "src/features/auth/AuthLayout.tsx"
  - "src/features/auth/guards.tsx"
  - "src/features/account/**"
  - "src/features/home/**"
  - "src/routes.tsx"
---

# The screens

- Apple-style: a floating label inside the field (`FloatingField`), a round arrow button (`ArrowButton`), `motion` for the animations, the system font stack and the system light/dark theme (`prefers-color-scheme`, no switch).
- Sign-in has two steps: the email is checked in the browser (no request: an answer about the email alone would tell which accounts exist), the password slides in by itself once the email looks like one (Enter then moves to it), hidden and `inert` before that. A refusal says once "Invalid email or password." (never which of the two), keeps the email, clears the password and focuses it.
- Sign-up shows the one rule of the password (8 to 128 characters, as the service checks) and ticks it off while the user types; there is no composition rule (decision on passwords in `architecture/security.md`).
- The feed (`features/videos/FeedPage.tsx`, `/`) and the page of a video (`VideoPage.tsx`, `/videos/:videoId`) are inside `AppLayout` (the name, "Upload", "Account") and behind `RequireUser`: a guest is sent to the sign-in page, as the files are for whoever has a token (0039). The feed is read a page at a time with the cursor (`use-feed.ts`, `useInfiniteQuery`, "Load more"). Notifications (`features/notifications/`, decision 0041): `RequireUser` mounts `NotificationToasts`, which follows `GET /notifications/stream` of `notification` with `fetch` (`stream.ts`: the token in the header, the last event id on a reconnect, a renewal of the token on a 401, a pause of 3 seconds between connections; `sse.ts` parses the events) and shows each notification for 15 seconds ("Watch" for a ready video, "See my videos" and the reason for a failed one). A notification also makes the lists stale (`my-videos`, and the feed for a ready video), so they are up to date at once. "My videos" (`MyVideosPage.tsx`, `/my-videos`, `use-my-videos.ts`) lists the videos of the user in any status: "Processing" (`uploaded`), "Ready" (a link to the page), "Failed" with a plain sentence for the reason code. The list is asked again every 3 seconds while a video is processing, and for 10 asks while it is empty (a video that was just uploaded reaches the catalog by an event a moment later), so it changes without a reload (E10-S6); real-time notifications are E10-S7. A video that is not there or not ready is "not available": the catalog answers 404 for both and the client does not tell them apart.
- **Forgot password** (E10-S9): "Forgot password?" on the sign-in page opens `/forgot-password` (one field, "Send the link"; the same answer for every email, as auth gives: "If this email is registered, a link is on its way"); the link in the email opens `/reset-password?token=<secret>`, where the new password is set (`ResetPasswordPage`). A link that is old, used, or made up shows "This link is not valid or has expired" and a link to ask for a new one; so does an address without the token. Both pages are open to everyone (not behind `RequireGuest`): the link is opened by whoever has it.
- **The account page** (`features/account/AccountPage.tsx`): "Email" (a new address and the password) and "Password" (the current one and a new one). A wrong password is a 403 of auth and shows under the field, never as an expired token (the client of `accountClient` renews the token on a 401 only). After a change of the password auth has ended every session, so the client signs the user out (the redirect to the sign-in page is the signal, and the text above the button says it first); after a change of the email the form says "Your email is now ..." and clears.
- A preview is fetched with the token and shown from the bytes (`Preview.tsx`): `<img src>` cannot send `Authorization` (0039). The place of the picture stays when it cannot be had. The object URL of the bytes is given back when the card goes.
- `src/routes.tsx` lists the routes (the tests render the same list); `RequireUser` and `RequireGuest` render nothing until auth has answered, so a reload does not bounce a signed-in user to the sign-in page.
