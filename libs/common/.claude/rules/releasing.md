---
paths:
  - "pyproject.toml"
---

# Releasing

1. Change the code and raise `version` in `pyproject.toml` (a change inside a minor version must stay backward compatible; a breaking change needs a new major version).
2. Merge the pull request after the checks pass.
3. Tag the merge commit `common-vX.Y.Z` (the same number as `version`) and push the tag. The release workflow checks that the tag equals `version` and that the commit is on `main`, runs the checks, and creates a GitHub Release.

Services upgrade on their own schedule: change the tag in the service's `pyproject.toml`, then `uv lock --upgrade-package mytube-common`.

To try an unreleased change in a service without touching its lock: `uv run --with-editable ../../libs/common <command>` from the service folder.
