---
paths:
  - "src/features/auth/session.ts"
  - "src/features/auth/session-store.ts"
  - "src/api/session-middleware.ts"
  - "tests/features/auth/session.test.ts"
  - "tests/api/session-middleware.test.ts"
---

# The session

- `src/features/auth/session-store.ts` (Zustand) holds the status (`loading`, `signed-in`, `guest`) and the access token, **only in memory**; `session.ts` has `startSession`, `logIn`, `signUp`, `logOut` and `refreshSession`. They return a result (`ok`, or a reason: `invalid-credentials`, `email-taken`, `invalid-input` with the fields named by the 422, `unavailable`) and never throw for a refusal.
- The application starts by asking auth for a token with the refresh cookie (`startSession`): after a reload the token is gone from memory, the cookie is not. Several callers at the same moment share **one** request (React StrictMode starts effects twice, and a page may get several 401 together).
- `src/api/session-middleware.ts` is for the clients of the **other** services (never for auth itself): it sends `Authorization: Bearer`, and on a 401 renews the token (shared, as above) and repeats the request once with its body, so the user does not notice an expired token. A request whose token was replaced meanwhile is only repeated; a guest's 401 is not retried; a second 401 is the answer, with no loop.
- Sign-up gives no token (201 only), so `signUp` logs in with the same credentials. A logout first gives up the uploads that were not sent (`discardUnsent`, it waits at most 3 s: they would count against the quota for two days and this browser can no longer go on with them), then forgets the token, clears the cache of the data of the services, and removes what the browser kept for the user (the tiles of the uploads, the records of what a file's upload was, the preferences of the player).
- **Only a 401 of `/refresh` signs a user out.** A dropped network, a 5xx, or a 429 says nothing about the cookie, so a user who is signed in stays so and the next request tries again (the start of the application has no user to keep, so it is a guest). What `localStorage` holds is read through `zod`: a tile of `pending-uploads` that is not what the code wrote is dropped, the others stay.
