# 0035. The web client: Vite, React, TypeScript, oxlint, shadcn/ui

**Status:** accepted · **Date:** 2026-10-20

## Context

The client (E10) is a single-page application that calls each service directly (0019) and keeps the refresh token in an httpOnly cookie (0034). The stack for server state (TanStack Query) and client state (Zustand) was chosen earlier; the build, the tooling, the UI kit, and the tests were not.

## Options

- Build and dev server: Vite, Next.js, React Router as a framework.
- Package manager: npm, pnpm, yarn, bun.
- Router: React Router, TanStack Router.
- API client from OpenAPI: `openapi-typescript` with `openapi-fetch` (types only, a small client), or generators of whole clients and hooks (`orval`, `hey-api`).
- Linter: ESLint with typescript-eslint, or oxlint. TypeScript 7 (the native compiler) is what the Vite template installs.
- UI: Tailwind with shadcn/ui, CSS Modules, a component library (MUI, Mantine).
- Forms: react-hook-form with zod, or plain forms.
- Tests: Vitest with Testing Library and MSW, or Jest.

## Decision

- **Vite + React + TypeScript 7**, **pnpm**, **React Router**. Node and pnpm are pinned in `frontend/web/mise.toml`.
- **oxlint** (with the type-aware rules, which run on the native TypeScript 7) and **Prettier**. `typescript-eslint` does not support TypeScript 7 yet, so ESLint would have meant staying on TypeScript 6; oxlint is also what the Vite template ships. The rules we rely on (hooks, accessibility, floating promises, `any`) are turned on in `.oxlintrc.json`, because several of them are off by default. Going back to ESLint is possible when typescript-eslint supports TypeScript 7.
- **Tailwind CSS and shadcn/ui from the start.** The components are copied into `src/components/ui/` and are our code (they may be edited); the files generated from OpenAPI never are.
- **react-hook-form + zod** for forms. The client validates for convenience only, the rules stay in the services; their 422 answers are shown under the fields.
- **The API client** is generated from the OpenAPI specs: `openapi-typescript` makes the types, `openapi-fetch` is the small client with middleware, where the `Authorization` header and the refresh on 401 live. The specs are exported by the services into files in the repository (checked in CI to be up to date), so the client is generated without a running stack, and a change of a service API shows in the diff and in the TypeScript compiler.
- **Tests:** Vitest, Testing Library, and MSW (the network is replaced, not the code), Playwright for the end-to-end tests later (`tests/e2e/`): a cookie and CORS are behavior of a real browser.
- The addresses of the services are variables of the build (`VITE_*`, `.env`). A runtime configuration for a container comes with the deployment of the client.

## Consequences

- The client is checked and built in a fraction of a second with these Rust tools; the price is a younger ecosystem and fewer ready-made recipes than ESLint has.
- `src/components/ui/` is excluded from the linter, as the code of shadcn/ui is not ours to polish.
- The `cn` helper of shadcn/ui is the package `cn`, maintained by shadcn itself (checked before trusting a package of such a short name).
- The origin of the dev server, `http://localhost:5173`, is what `auth` allows in `AUTH_CORS_ORIGINS`.
