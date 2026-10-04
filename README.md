# my-tube

[![auth](https://github.com/bohdanbutko/my-tube/actions/workflows/auth.yml/badge.svg?branch=main)](https://github.com/bohdanbutko/my-tube/actions/workflows/auth.yml)
[![license](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

A simplified YouTube clone built as microservices.
A learning project: the product is deliberately simple, the practices mirror real-world projects
(event-driven architecture, hexagonal architecture, observability, TDD, Kubernetes later).

Goals, stack, and services: [`.claude/architecture/overview.md`](.claude/architecture/overview.md). Plan: [`.claude/backlog.md`](.claude/backlog.md).

## Repository layout

- `backend/` — services (Python, plus one in Rust)
- `frontend/` — the web client
- `libs/common/` — shared Python library

## Setup

All tools (Python, uv, Node, Rust) are installed and pinned by [mise](https://mise.jdx.dev/).

1. Install mise: <https://mise.jdx.dev/getting-started.html>
2. From the repository root:

   ```sh
   mise trust
   mise install
   ```

3. Check the versions:

   ```sh
   mise ls
   ```

Tool versions are defined in [`mise.toml`](mise.toml).
