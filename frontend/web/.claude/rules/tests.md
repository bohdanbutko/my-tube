---
paths:
  - "tests/**"
  - "vite.config.ts"
---

# Tests

- Vitest with Testing Library; the network is faked with MSW (`tests/mocks/server.ts`), and a request nobody described fails the test. The fake network starts at the top of `tests/setup.ts`, not in `beforeAll`: `openapi-fetch` keeps the `fetch` it finds when the client is created. MSW 3 renamed the option to `onUnhandledFrame`.
- `MotionGlobalConfig.skipAnimations` is on in `tests/setup.ts`, so an animation jumps to its end; a step that awaits (`trigger`, a request) still needs `waitFor`/`findBy`. `tests/helpers/render.tsx` renders the real routes at a path. Testing Library does not clean up by itself without Vitest globals, so `setup.ts` calls `cleanup()`.
- `tests/mocks/catalog.ts` has a fake catalog (a feed with cursors, pages of videos) and a fake streaming service (a picture for every key, and the `Authorization` it saw). jsdom has no object URLs, so `setup.ts` makes a preview "blob:preview"; queries do not retry in the tests.
- The answers of a fake service are typed with the generated types, so they cannot drift from the real API. A fake network rebuilds the request, so a test of what the client sends hands it its own `fetch` (`createAuthClient(fetch)`).
