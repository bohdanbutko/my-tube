# web

The web client (epic E10): TypeScript + React on Vite. Principles are in `.claude/` (`rules/frontend.md`, decisions 0019, 0034, 0035); this file holds only what is specific to the client.

## Status

The skeleton (Vite, React, TanStack Query, React Router, Tailwind, shadcn/ui, oxlint and oxfmt from Oxc, Vitest) and the typed client of `auth` generated from its OpenAPI file (E10-S1). The session (E10-S2, part 1): the access token in memory, the renewal of it, and the logic of signing up, logging in, and logging out. The screens (E10-S2, part 2): sign-in, sign-up, account, route guards. The upload of a video (E10-S3). The end-to-end test (part 3) lives in `tests/e2e/` (`mise run e2e` at the root, with the stack running).

## Run and test

From `frontend/web` (mise installs Node and pnpm; the tasks install the dependencies first):

```sh
cp .env.example .env     # the addresses of the services
mise run dev             # http://localhost:5173
mise run test            # vitest
mise run check           # oxlint (with types), oxfmt --check, tsc: what CI runs, changes nothing
mise run format          # oxlint --fix and oxfmt
mise run generate        # the API types from backend/*/openapi.json into src/api/
mise run build           # type-check and build into dist/
```

The same tasks run from the repository root: `mise run test web`, `mise run check`, `mise run format`.

## Configuration

Variables of the build, read once in `src/config.ts` (a missing one stops the start with a clear message). `.env` is git-ignored, `.env.example` lists every variable.

| Variable                   | Meaning                                  |
| -------------------------- | ---------------------------------------- |
| `VITE_AUTH_URL`            | Address of the `auth` service            |
| `VITE_VIDEO_UPLOADING_URL` | Address of the `video_uploading` service |

## The API client

- Every service writes its OpenAPI document to `backend/<service>/openapi.json` (`mise run openapi` in the service; a test of the service fails when the file is out of date). `mise run generate` turns it into `src/api/<service>/schema.d.ts`, and `src/api/<service>/client.ts` is the only code that knows the address and the types of that service (`openapi-fetch`).
- **Never edit `schema.d.ts`.** After a change of an API: `mise run openapi` in the service, then `mise run generate` here, then the TypeScript compiler lists every place that must follow. `mise run check` fails when the generated types are out of date, and the workflow runs when an `openapi.json` changes.
- The generator is a project of its own, `tools/openapi/` (its own `package.json` and lock file): `openapi-typescript` needs the JavaScript API of TypeScript 5, which TypeScript 7, the compiler of the client, does not have. Move it back to the client when the generator supports TypeScript 7.
- The clients keep cookies only for auth (`credentials: "include"`, decision 0034). The client of another service (`src/api/video-uploading/client.ts`) sends the `Authorization` header and no cookie, and uses the session middleware (renews the token on a 401 and repeats the request). `tools/generate.sh` knows the services by the pair `backend folder:client folder` (`video_uploading:video-uploading`); add a pair for a new service.

## The session

- `src/features/auth/session-store.ts` (Zustand) holds the status (`loading`, `signed-in`, `guest`) and the access token, **only in memory**; `session.ts` has `startSession`, `logIn`, `signUp`, `logOut` and `refreshSession`. They return a result (`ok`, or a reason: `invalid-credentials`, `email-taken`, `invalid-input` with the fields named by the 422, `unavailable`) and never throw for a refusal.
- The application starts by asking auth for a token with the refresh cookie (`startSession`): after a reload the token is gone from memory, the cookie is not. Several callers at the same moment share **one** request (React StrictMode starts effects twice, and a page may get several 401 together).
- `src/api/session-middleware.ts` is for the clients of the **other** services (never for auth itself): it sends `Authorization: Bearer`, and on a 401 renews the token (shared, as above) and repeats the request once with its body, so the user does not notice an expired token. A request whose token was replaced meanwhile is only repeated; a guest's 401 is not retried; a second 401 is the answer, with no loop.
- Sign-up gives no token (201 only), so `signUp` logs in with the same credentials. A logout forgets the token and clears the cache of the data of the services.

## The screens

- Apple-style: a floating label inside the field (`FloatingField`), a round arrow button (`ArrowButton`), `motion` for the animations, the system font stack and the system light/dark theme (`prefers-color-scheme`, no switch).
- Sign-in has two steps: the email is checked in the browser (no request: an answer about the email alone would tell which accounts exist), the password slides in by itself once the email looks like one (Enter then moves to it), hidden and `inert` before that. A refusal says once "Invalid email or password." (never which of the two), keeps the email, clears the password and focuses it.
- Sign-up shows the one rule of the password (8 to 128 characters, as the service checks) and ticks it off while the user types; there is no composition rule (decision on passwords in `architecture/security.md`).
- `src/routes.tsx` lists the routes (the tests render the same list); `RequireUser` and `RequireGuest` render nothing until auth has answered, so a reload does not bounce a signed-in user to the sign-in page.

## The upload of a video

E10-S3, decision 0036. `src/features/upload/`:

- `upload.ts` is the logic and never throws (how it ended is the result: `ok`, `invalid-input` with the fields, `interrupted`, `cancelled`). It starts the upload, signs the URLs of the parts in batches, sends the parts straight to the storage (3 at a time, each part up to 3 tries; a 403 means the URL has expired, so it asks for a new one), and confirms. If the confirmation names missing parts it sends them and confirms again (up to 3 times).
- It goes on after a reload or a drop: the id of the upload is kept in `localStorage` by the name, size, and time of change of the file (`upload-record.ts`); the next call asks the service which parts the storage has (`GET /uploads/{id}`) and sends only the rest. A service that no longer knows the upload (it expired) means a new one is started. The record is dropped when the upload is confirmed.
- `put-part.ts` sends a part with `XMLHttpRequest`, the only API that tells how much of a body has gone. It sends no `Authorization`: the signed URL is the credential, and the access token must not go to the storage. The browser asks the bucket first (CORS preflight): the rule of the bucket is in `infra/storage/buckets.yml`.
- `UploadPage.tsx` is the form (title, description, a file), the progress bar (`role="progressbar"`, animated by `motion`), Cancel, and Try again. The page keeps the values of the form, so Try again continues the same upload.
- The tests fake both the service and the storage with one state (`tests/mocks/uploading.ts`: parts, failures, a part held in the air, the CORS answer of the bucket), so they follow a file from the first PUT to the confirmation.

## Tests

- Vitest with Testing Library; the network is faked with MSW (`tests/mocks/server.ts`), and a request nobody described fails the test. The fake network starts at the top of `tests/setup.ts`, not in `beforeAll`: `openapi-fetch` keeps the `fetch` it finds when the client is created. MSW 3 renamed the option to `onUnhandledFrame`.
- `MotionGlobalConfig.skipAnimations` is on in `tests/setup.ts`, so an animation jumps to its end; a step that awaits (`trigger`, a request) still needs `waitFor`/`findBy`. `tests/helpers/render.tsx` renders the real routes at a path. Testing Library does not clean up by itself without Vitest globals, so `setup.ts` calls `cleanup()`.
- The answers of a fake service are typed with the generated types, so they cannot drift from the real API. A fake network rebuilds the request, so a test of what the client sends hands it its own `fetch` (`createAuthClient(fetch)`).

## Local specifics

- `src/` holds the code, `tests/` the tests; features live in `src/features/<name>/`.
- `src/components/ui/` is shadcn/ui: **our code, it may be edited** (add more with `pnpm dlx shadcn@latest add <component>`). The files generated from OpenAPI are the opposite: never edited by hand.
- The alias `@/` points to `src/` (set in `tsconfig.json`, `tsconfig.app.json`, and `vite.config.ts`).
- The width of a line is 100 and the imports are sorted and grouped (`sortImports`, the counterpart of `organizeImports` in Python), both in `.oxfmtrc.json`: the formatter does it, so the editor, `mise run format`, and CI agree. Unused imports are reported by oxlint as errors; the editor can remove them on save with the setting `oxc.fixKind: safe_fix_or_suggestion`. Several oxlint rules are off by default and turned on in `.oxlintrc.json`; add a rule there when a mistake is not caught.
- The tests bring their own addresses (`test.env` in `vite.config.ts`) and do not read `.env`.
