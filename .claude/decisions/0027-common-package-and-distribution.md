# 0027. The common library: package name and how services get it

**Status:** accepted; the credentials part is replaced by 0028 · **Date:** 2026-10-14

## Context

Decision 0008 chose a shared library versioned with git tags and consumed as a uv git dependency. Two details were open. The folder is `libs/common`, but a top-level import named `common` can collide with a package of the same name from PyPI. And the repository is private, while the Python base image has no `git`, so building a service image has to fetch the library with git and credentials.

## Options

- A path dependency (`../../libs/common`): no credentials, but every change reaches every service at once, and the image build context must contain `libs/`. Rejected in 0008.
- A git dependency pinned to a tag (0008): credentials and `git` are needed at build time.
- Wheels published to a private index: the cleanest for a larger team, too heavy now.

## Decision

The git dependency stays. Names: the folder is `libs/common`, the distribution is `mytube-common`, the import is `mytube_common`.

- A service declares `mytube-common = { git = "ssh://git@github.com/bohdanbutko/my-tube.git", subdirectory = "libs/common", tag = "common-vX.Y.Z" }`. `uv.lock` records the commit, so a new tag changes nothing until the service upgrades on purpose (change the tag, run `uv lock --upgrade-package mytube-common`).
- Credentials at build time: the SSH agent locally (`docker build --ssh default`, `build.ssh` in Compose) and the workflow token in CI, passed as a BuildKit secret that rewrites the SSH address to HTTPS for one command. Nothing is left in the image.
- The service Dockerfile becomes multi-stage: the builder stage has `git`, the final stage only receives the virtual environment.
- A release is a git tag `common-vX.Y.Z`. A workflow checks that the tag equals `version` in `libs/common/pyproject.toml`, runs the checks, and creates a GitHub Release.
- Unreleased changes are tried in a service with `uv run --with-editable ../../libs/common <command>`; it does not touch the service's lock.

## Consequences

- Rolling a fix of `common` out to the services takes one small pull request per service. That is the price of their independence.
- Six Dockerfiles, Compose files, and service workflows change once; the template carries the change.
- If the repository becomes public, the credentials are not needed any more (HTTPS without a token).
- Bumping `version` is part of every release; the tag check catches a forgotten bump.
