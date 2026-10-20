# web

The web client (epic E10): TypeScript + React on Vite. Principles are in `.claude/` (`rules/frontend.md`, decisions 0019, 0034, 0035); this file holds only what is specific to the client.

## Status

The skeleton (Vite, React, TanStack Query, React Router, Tailwind, shadcn/ui, oxlint and oxfmt from Oxc, Vitest) and the typed client of `auth` generated from its OpenAPI file (E10-S1). The sign-up, login, and logout screens with the token handling (E10-S2) come next.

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

| Variable        | Meaning                       |
| --------------- | ----------------------------- |
| `VITE_AUTH_URL` | Address of the `auth` service |

## The API client

- Every service writes its OpenAPI document to `backend/<service>/openapi.json` (`mise run openapi` in the service; a test of the service fails when the file is out of date). `mise run generate` turns it into `src/api/<service>/schema.d.ts`, and `src/api/<service>/client.ts` is the only code that knows the address and the types of that service (`openapi-fetch`).
- **Never edit `schema.d.ts`.** After a change of an API: `mise run openapi` in the service, then `mise run generate` here, then the TypeScript compiler lists every place that must follow. `mise run check` fails when the generated types are out of date, and the workflow runs when an `openapi.json` changes.
- The generator is a project of its own, `tools/openapi/` (its own `package.json` and lock file): `openapi-typescript` needs the JavaScript API of TypeScript 5, which TypeScript 7, the compiler of the client, does not have. Move it back to the client when the generator supports TypeScript 7.
- The clients keep cookies only for auth (`credentials: "include"`, decision 0034); a later client of another service sends the `Authorization` header and no cookie.

## Tests

- Vitest with Testing Library; the network is faked with MSW (`tests/mocks/server.ts`), and a request nobody described fails the test. The fake network starts at the top of `tests/setup.ts`, not in `beforeAll`: `openapi-fetch` keeps the `fetch` it finds when the client is created. MSW 3 renamed the option to `onUnhandledFrame`.
- The answers of a fake service are typed with the generated types, so they cannot drift from the real API. A fake network rebuilds the request, so a test of what the client sends hands it its own `fetch` (`createAuthClient(fetch)`).

## Local specifics

- `src/` holds the code, `tests/` the tests; features live in `src/features/<name>/`.
- `src/components/ui/` is shadcn/ui: **our code, it may be edited** (add more with `pnpm dlx shadcn@latest add <component>`). The files generated from OpenAPI are the opposite: never edited by hand.
- The alias `@/` points to `src/` (set in `tsconfig.json`, `tsconfig.app.json`, and `vite.config.ts`).
- The width of a line is 100 and the imports are sorted and grouped (`sortImports`, the counterpart of `organizeImports` in Python), both in `.oxfmtrc.json`: the formatter does it, so the editor, `mise run format`, and CI agree. Unused imports are reported by oxlint as errors; the editor can remove them on save with the setting `oxc.fixKind: safe_fix_or_suggestion`. Several oxlint rules are off by default and turned on in `.oxlintrc.json`; add a rule there when a mistake is not caught.
- The tests bring their own addresses (`test.env` in `vite.config.ts`) and do not read `.env`.
