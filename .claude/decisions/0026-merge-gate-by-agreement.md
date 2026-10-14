# 0026. The merge gate is an agreement while the repository is private

**Status:** accepted · **Date:** 2026-10-14

## Context

E1-S8 asks that a pull request with a failing test cannot be merged. On GitHub this needs branch protection or a ruleset with required status checks. For a private repository both are available only on a paid plan (the API answers "Upgrade to GitHub Pro or make this repository public"). The repository is private and on the free plan.

## Options

- Make the repository public: protection and rulesets become free. The history, the agent documentation in `.claude/`, and the author email in the package metadata become public. The history was checked for secrets (none).
- Pay for a plan only for this feature: not justified for a learning project.
- Keep the repository private and merge only after green checks, by agreement.

## Decision

The third option for now. Every pull request is merged only after all of its checks pass (`gh pr checks <number> --watch`, then `gh pr merge`). The CI workflows themselves are in place and run on every pull request and on `main`.

## Consequences

- Nothing in GitHub stops a red merge; the discipline is the author's. A red run on `main` is fixed at once.
- If the repository becomes public (or a paid plan is taken), protection of `main` is enabled the same day. The required checks are `check` and `image` of every service, `validate`, and `smoke` of the infrastructure workflow.
- The "cannot be merged" part of the E1-S8 criterion is met by this agreement, not by a mechanism.
