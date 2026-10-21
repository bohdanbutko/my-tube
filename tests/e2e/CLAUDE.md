# e2e

End-to-end tests (Playwright) through the browser against the running stack (`mise run stack up` at the root). A project of its own (decision 0025): it defines the task `e2e`, not `test`, so `mise run test` never needs the stack. Rules: `.claude/rules/tests.md`.

```sh
mise run e2e        # here, or at the root; installs the dependencies and Chromium first
```

- Playwright starts the dev server of the web client itself (`webServer` in `playwright.config.ts`, `mise run dev` in `frontend/web`) and uses one that is already running on 5173. The address of auth is set there (`http://localhost:8000`).
- The stack keeps its data between runs, so a test makes its own data (an email with the time in it) and never relies on an empty database.
- Scenarios so far (`specs/`): sign up, keep the session over a reload, sign out, a wrong password, sign in (`auth.spec.ts`); upload of a 20 MB file in two parts from the browser straight to the storage (`upload.spec.ts`, it needs the CORS rule of the bucket from `mise run storage-buckets`). Not in CI yet: it needs the whole stack, which is a job of its own.
