---
paths:
  - ".github/workflows/**"
---

# CI (GitHub Actions)

- Each service and `common` have their own workflow, triggered only by changes in their folder (path filters).
- CI installs tools with mise, the same way as locally.
- Each mise task has one job (`check` static checks, `test` tests, `format` fixes files), so the workflow runs them as separate steps.
- Required checks: tests, linters, the hexagonal dependency rule, Avro schema compatibility through the Schema Registry API.

More: `.claude/architecture/testing.md`.
