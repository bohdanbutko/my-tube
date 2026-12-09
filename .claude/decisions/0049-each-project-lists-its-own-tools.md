# 0049. Each project lists its own tools

**Status:** accepted · **Date:** 2026-12-09 · **Changes:** 0016 (the root `mise.toml` no longer pins everything)

## Context

The root `mise.toml` pinned the tools of the whole repository (Python, uv, Node, Rust, and the rest), and the projects took them from it, as mise merges the files of the folders above. The services then worked only inside this repository: `uv` of a Python service, `helm` and `yq` of `deploy`, and the Rust of `video_streaming` came from the root. The author wants a service to say what it needs, so that it can be taken out of the monorepo later.

## Options

- Keep everything in the root: one place for the versions, but no project can stand alone.
- Every project lists its tools; the root keeps what its own tasks use.

## Decision

The second. A project's `mise.toml` has every tool its tasks run (`python` and `uv` for a Python service, plus `conda:ffmpeg` for `video_processing`; `node` and `pnpm` for the client and for `e2e`; `helm` and `yq` for `deploy`). `video_streaming` takes the Rust toolchain from its `rust-toolchain.toml` only (version, `rustfmt`, `clippy`), and its `mise.toml` asks mise to read that file (`idiomatic_version_file_enable_tools`), so it does not depend on the setting of whoever runs it; rustup reads the same file.

The root `mise.toml` has only what the tasks of the root use: `gh`, `yq`, `uv`, `python` (the tasks are Python scripts and bash), `node` (`docs-format`), `helm`, `kind`, `kubectl` (the local cluster). Each line says why it is there. The CI filters of the services do not watch it any more (the `infra` workflow does).

The root task `mise run install` installs the tools of the root and then of every project, each in its own folder; `mise install` at the root installs the root's tools only.

## Consequences

- A project copied alone into a folder gets its tools (checked by copying each project and listing what mise resolves).
- A version that two projects share (Python 3.14.8, uv 0.12.21, Node, pnpm) is written in each of them and changed in each; nothing checks that they agree. The Python version is also in the `Dockerfile` and `pyproject.toml` of each service, as before.
- `mise run install` replaces `mise install` in the setup of the repository.
