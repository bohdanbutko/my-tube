# e2e

End-to-end tests (Playwright) through the browser against the running stack (`mise run stack up` at the root). A project of its own (decision 0025): it defines the task `e2e`, not `test`, so `mise run test` never needs the stack. Rules: `.claude/rules/tests.md`.

```sh
mise run e2e        # here, or at the root; installs the dependencies and Chromium first
```

## Details

They live in `.claude/rules/` and load by themselves when you open the files they describe:

| Rule                 | About                                                    |
| -------------------- | -------------------------------------------------------- |
| `rules/scenarios.md` | the dev server, the data of a test, the scenarios so far |
