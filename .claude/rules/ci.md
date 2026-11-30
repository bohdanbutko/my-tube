---
paths:
  - ".github/workflows/**"
---

# CI (GitHub Actions)

**GitHub Actions is off (decision 0046): the free minutes are used up.** The checks below run locally before a merge (`mise run check`, `mise run test`, and `mise run schemas-register` / `mise run e2e` when events or the stack change). The workflows stay in place for when Actions is back on.

- Each service and `common` have their own workflow, triggered only by changes in their folder (path filters). The steps of a Python service are written once, in the reusable workflow `python-service.yml`; the file of a service only says when to run and passes its folder, its compose service name, and what its image needs (a throwaway password, a signing key).
- CI installs tools with mise, the same way as locally.
- Each mise task has one job (`check` static checks, `test` tests, `format` fixes files), so the workflow runs them as separate steps.
- Required checks: tests, linters, the hexagonal dependency rule, Avro schema compatibility through the Schema Registry API.

More: `.claude/architecture/testing.md`.
