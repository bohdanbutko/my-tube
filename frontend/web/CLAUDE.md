# web

The web client (epic E10): TypeScript + React on Vite. Principles are in `.claude/` (`rules/frontend.md`, decisions 0019, 0034, 0035); this file holds only what is specific to the client.

## Status

The skeleton (Vite, React, TanStack Query, React Router, Tailwind, shadcn/ui, oxlint and oxfmt from Oxc, Vitest) and the typed client of `auth` generated from its OpenAPI file (E10-S1). The session (E10-S2, part 1): the access token in memory, the renewal of it, and the logic of signing up, logging in, and logging out. The screens (E10-S2, part 2): sign-in, sign-up, account, route guards. The upload of a video (E10-S3; since I-49 it is the plus tile of "my videos", not a page). The feed and the page of a video (E10-S4): `/` is the feed (a card plays the first 15 seconds of the lowest rendition, silent, when the pointer rests on it: `HoverClip.tsx`, I-33), `/videos/:videoId` the page; the edit of the title and the description by the author (E6-S5), the reset of a forgotten password (E10-S9) and the change of the email and the password on the account page (E3-S6), real-time notifications (E10-S7: a toast when a video is ready or failed, over the stream of `notification`), "my videos" with the processing status (E10-S6, `/my-videos`, kept up to date by the notifications), the profile on the account page, the picture in the header, and the name of the author (E10-S8, decision 0042), the player (E10-S5): hls.js, the token on every request through `xhrSetup`, nothing loads until play, native controls with the quality by hand or by itself, the volume the viewer left (`localStorage` `player-preferences`), and keys on the video (space or k, the arrows, j and l, m: `player-shortcuts.ts`; I-32). The end-to-end test (part 3) lives in `tests/e2e/` (`mise run e2e` at the root, with the stack running).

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

## Details

They live in `.claude/rules/` and load by themselves when you open the files they describe:

| Rule                     | About                                                                                     |
| ------------------------ | ----------------------------------------------------------------------------------------- |
| `rules/api-client.md`    | the OpenAPI files, the generated types, the clients of the services, the generator        |
| `rules/session.md`       | the access token in memory, the renewal, sign up, log in, log out, the session middleware |
| `rules/screens.md`       | the look of the screens, the two steps of sign-in, the route guards                       |
| `rules/upload.md`        | the upload of a video (decision 0036): parts, resume, progress                            |
| `rules/tests.md`         | Vitest, MSW, animations in tests, the typed fake answers                                  |
| `rules/configuration.md` | the variables of the build                                                                |

## Local specifics

- `src/` holds the code, `tests/` the tests; features live in `src/features/<name>/`.
- `src/components/ui/` is shadcn/ui: **our code, it may be edited** (add more with `pnpm dlx shadcn@latest add <component>`). The files generated from OpenAPI are the opposite: never edited by hand.
- The alias `@/` points to `src/` (set in `tsconfig.json`, `tsconfig.app.json`, and `vite.config.ts`).
- The width of a line is 100 and the imports are sorted and grouped (`sortImports`, the counterpart of `organizeImports` in Python), both in `.oxfmtrc.json`: the formatter does it, so the editor, `mise run format`, and CI agree. Unused imports are reported by oxlint as errors; the editor can remove them on save with the setting `oxc.fixKind: safe_fix_or_suggestion`. Several oxlint rules are off by default and turned on in `.oxlintrc.json`; add a rule there when a mistake is not caught.
- The tests bring their own addresses (`test.env` in `vite.config.ts`) and do not read `.env`.
