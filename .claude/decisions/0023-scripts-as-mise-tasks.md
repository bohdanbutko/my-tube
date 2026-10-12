# 0023. Scripts are mise tasks

**Status:** accepted · **Date:** 2026-10-12

## Context

The project needs scripts that developers and CI run: creating Kafka topics, starting and stopping the infrastructure, running the tests of one or all services. mise already pins the tools and CI installs them through mise, the same way as locally (0016, `rules/ci.md`), so every script runs under mise anyway.

## Options

- A `scripts/` folder with plain scripts: independent of mise, but not discoverable through one command, and the tools they need are not guaranteed to be on `PATH`.
- Commands written inline in `mise.toml` (`[tasks]`): short, but unreadable once a script grows.
- mise file tasks in `.mise/tasks/`: one executable file per task, any language through the shebang, a description in the `#MISE` header.
- Scripts in `scripts/` wrapped by mise tasks: an extra layer with no consumer outside mise.

## Decision

Every script that a person or CI runs is a mise file task in `.mise/tasks/`, started with `mise run <name>`. The tools it needs are declared in `mise.toml` (for example `yq` for the topics task). Data a task reads lives outside the script, in `infra/` (for example `infra/kafka/topics.yml`).

A script that is run by something other than mise (a Dockerfile entrypoint, a container, a Kubernetes job) lives next to that consumer, for example in the service's folder.

## Consequences

- One command lists all tasks: `mise tasks ls`. The tools come from `mise.toml`, so a task does not depend on what happens to be installed.
- mise does not install Docker or Git; they stay in the README requirements.
- Running the file directly instead of through `mise run` skips the tool `PATH`.
- The folder is hidden, so the README mentions the commands to run.
- On macOS the system `bash` is old: tasks stay compatible with it or pin a newer one in `mise.toml`.
- The first task is `kafka-topics`; the file moved from `mise-tasks/` to `.mise/tasks/`.
