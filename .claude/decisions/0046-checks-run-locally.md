# 0046. Checks run locally while GitHub Actions is off

**Status:** superseded on 2026-12-09 (GitHub Actions is on again, the gate of 0026 is back) · **Date:** 2026-11-30 · **Changes:** 0026 (the gate is now local checks)

## Context

The monthly free minutes of GitHub Actions for a private repository are used up, so no workflow can run until they renew. Decision 0026 made the merge gate an agreement: a pull request is merged after all its checks are green on GitHub.

## Options

- Pay for minutes or make the repository public: not justified for a learning project (the same reasoning as 0026).
- Keep Actions on and wait for the quota: every pull request would stay without a verdict.
- Turn Actions off and run the same checks on the machine of the author before a merge.

## Decision

The third option. Actions is switched off for the repository (`gh api -X PUT repos/<owner>/<repo>/actions/permissions -F enabled=false`). The workflows in `.github/workflows/` stay as they are, so turning it back on needs no change in files.

Before a pull request is merged, the author runs on the branch:

- `mise run check` and `mise run test` at the root (or `mise run check <project>` and `mise run test <project>` for the projects the change touches, when it touches only them).
- For a change of an event schema, the infrastructure, or what the stack runs: `mise run schemas-register` against the running stack, and `mise run e2e` (and `mise run resilience` when the delivery of events changes).

A pull request is merged only when these pass, and its description says which were run. Docs-only changes need no checks.

## Consequences

- Nothing proves a run: the discipline is the author's, as in 0026.
- The release workflow does not run either, so a `common-vX.Y.Z` tag creates no GitHub Release until Actions is back on.
- When the minutes renew (or a plan is taken), Actions is switched on again and the gate of 0026 returns; this decision is then marked superseded.
