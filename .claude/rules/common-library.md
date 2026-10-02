---
paths:
  - "libs/common/**"
---

# The common library

- Infrastructure code only, no business logic. Domain models and event models do not belong here.
- Changes within a minor version must be backward compatible. Breaking changes require a new major version.
- A release is a git tag `common-vX.Y.Z`. Services upgrade to a new version on their own schedule.

More: `.claude/architecture/shared-library.md`.
