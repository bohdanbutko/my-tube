# 0028. One build token for the private common library, locally and in CI

**Status:** accepted · **Date:** 2026-10-14

## Context

Decision 0027 planned two ways to give an image build access to the private repository: the SSH agent locally and the workflow token in CI. Building the template showed that one way is enough and simpler.

## Options

- The SSH agent locally (`--ssh default`) and a token in CI: two mechanisms, host keys to trust inside the build, an agent that must be running.
- A token as a BuildKit secret everywhere: locally it comes from the GitHub CLI (`gh auth token`), in CI from the workflow token.

## Decision

A token as a BuildKit secret everywhere. `uv.lock` keeps the ssh address of the library, so developers fetch it with their own SSH key on the host. During an image build the Dockerfile reads the secret and, through `GIT_CONFIG_COUNT` in the environment of that single command, tells git to use https with the token instead of the ssh address. Nothing is written to a layer or to a git config file.

- The Dockerfile is multi-stage: `git` exists only in the builder stage; the final image gets just the virtual environment.
- Compose passes the secret from the environment variable `GITHUB_TOKEN` (`build.secrets`). `mise run stack:up` sets it from `gh auth token` when it is not set.
- CI jobs that run `uv` rewrite the ssh address with `git config` and the workflow token; the image jobs pass the workflow token as `GITHUB_TOKEN`.
- Workflows and Dockerfiles install with `uv sync --locked`, which fails when `uv.lock` does not match `pyproject.toml` (for example, after a changed tag that was not re-locked). The image job also compares the installed version of `mytube-common` with the pinned tag.

## Consequences

- A developer needs the GitHub CLI logged in (`gh` is pinned in `mise.toml`) and an SSH key for GitHub.
- Verified: the image has the pinned version, `git` and the token are not in the final image or in its history, a missing token fails the build with a clear message, and the final image is smaller than the single-stage one.
- BuildKit does not use the secret as a cache key: a cached layer is reused even with a different token.
- Decision 0027 stays in force for the names, the git dependency on a tag, and the release flow; only its credentials part is replaced by this record.
