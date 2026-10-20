# web

The web client (epic E10): TypeScript + React on Vite. Principles are in `.claude/` (`rules/frontend.md`, decisions 0019, 0034, 0035); this file holds only what is specific to the client.

## Status

The skeleton: Vite, React, TanStack Query, React Router, Tailwind, shadcn/ui, the tests, and the tooling (oxlint and oxfmt, both from Oxc). The typed API client (E10-S1) and the sign-up, login, and logout (E10-S2) come next.

## Run and test

From `frontend/web` (mise installs Node and pnpm; the tasks install the dependencies first):

```sh
cp .env.example .env     # the addresses of the services
mise run dev             # http://localhost:5173
mise run test            # vitest
mise run check           # oxlint (with types), oxfmt --check, tsc: what CI runs, changes nothing
mise run format          # oxlint --fix and oxfmt
mise run build           # type-check and build into dist/
```

The same tasks run from the repository root: `mise run test web`, `mise run check`, `mise run format`.

## Configuration

Variables of the build, read once in `src/config.ts` (a missing one stops the start with a clear message). `.env` is git-ignored, `.env.example` lists every variable.

| Variable        | Meaning                       |
| --------------- | ----------------------------- |
| `VITE_AUTH_URL` | Address of the `auth` service |

## Local specifics

- `src/` holds the code, `tests/` the tests; features live in `src/features/<name>/`.
- `src/components/ui/` is shadcn/ui: **our code, it may be edited** (add more with `pnpm dlx shadcn@latest add <component>`). The files generated from OpenAPI are the opposite: never edited by hand.
- The alias `@/` points to `src/` (set in `tsconfig.json`, `tsconfig.app.json`, and `vite.config.ts`).
- The width of a line is 100 and the imports are sorted and grouped (`sortImports`, the counterpart of `organizeImports` in Python), both in `.oxfmtrc.json`: the formatter does it, so the editor, `mise run format`, and CI agree. Unused imports are reported by oxlint as errors; the editor can remove them on save with the setting `oxc.fixKind: safe_fix_or_suggestion`. Several oxlint rules are off by default and turned on in `.oxlintrc.json`; add a rule there when a mistake is not caught.
- The tests bring their own addresses (`test.env` in `vite.config.ts`) and do not read `.env`.
