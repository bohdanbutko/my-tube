# e2e

End-to-end tests (Playwright) through the browser against the running stack (`mise run stack up` at the root). A project of its own (decision 0025): it defines the task `e2e`, not `test`, so `mise run test` never needs the stack. Rules: `.claude/rules/tests.md`.

```sh
mise run e2e        # here, or at the root; installs the dependencies and Chromium first
```

In CI the workflow `e2e.yml` starts the whole stack and runs the specs and the resilience scenarios after every merge into `main` and on request (about 20 minutes; the traces of Playwright are kept when it fails).

## Details

They live in `.claude/rules/` and load by themselves when you open the files they describe:

| Rule                 | About                                                    |
| -------------------- | -------------------------------------------------------- |
| `rules/scenarios.md` | the dev server, the data of a test, the scenarios so far |
