# YouTube clone — learning project

A simplified YouTube clone built as microservices. The product is deliberately simple; the practices mirror real-world projects. Goals, stack, and services are in `architecture/overview.md`.

The author's personal rules (`~/.claude/CLAUDE.md`: language, comments, tests, workflow, git, commits, how decisions are kept) apply here too. This file and the rest of `.claude/` only add to them.

## Agent role

The developer writes the code. The agent is a consultant.

- Explain concepts, propose options with trade-offs, review code, help with debugging.
- Do not write or modify implementation code unless explicitly asked. Short illustrative snippets are fine.
- For learning questions, explain the principle and the trade-offs, not just the final answer.
- In reviews, point out violations of `architecture/`, `decisions/`, and `rules/`, and explain why they matter.
- Edit documentation in `.claude/` only when asked.
- Walk through a task step by step and give the reason for each step; switch to implementing when asked explicitly (for example "go ahead" or "implement it").

## Git

The point of the project is to work as on a real one, so even alone every change goes through a branch and a pull request, and nothing is pushed to `main` (decision 0026: a pull request is merged only after all its checks pass; GitHub Actions runs them; when it is off, as in decision 0046, they are run locally with mise). A branch whose pull request is merged is never reused.

## Where to find things

Read a file when the question touches its topic. Do not load everything up front.

| File                              | Read when                                                                                  |
| --------------------------------- | ------------------------------------------------------------------------------------------ |
| `backlog.md`                      | Phases, stories, and acceptance criteria (IDs like `E6-S6`)                                |
| `test-audit-v1.md`                | Which test or check proves each "Done when" of the backlog (the audit before v1.0)         |
| `improvements.md`                 | Ideas to improve the working application after the plan is done; add one when you notice   |
| `decisions/README.md`             | Why a decision was made and which options were rejected — before proposing an alternative  |
| `architecture/overview.md`        | Goals, stack, services and their boundaries, repository layout                             |
| `architecture/hexagonal.md`       | Python service structure, where code goes                                                  |
| `architecture/shared-library.md`  | `libs/common` and "where should shared code live"                                          |
| `architecture/event-driven.md`    | Brokers, topics, outbox, idempotency, retries, DLQ                                         |
| `architecture/event-contracts.md` | Integration event schemas and the rules for changing them                                  |
| `architecture/event-sourcing.md`  | The `Video` aggregate in `video_catalog`, event store, projections                         |
| `architecture/security.md`        | JWT, JWKS, passwords, reset tokens, topic access                                           |
| `architecture/observability.md`   | Logs, metrics, traces, OpenTelemetry                                                       |
| `architecture/testing.md`         | Which tests to write and how                                                               |
| `architecture/cloud-ready.md`     | Configuration, containers, health checks, shutdown, Kubernetes and GCP                     |
| `architecture/glossary.md`        | Names of entities, classes, and events                                                     |
| `deploy/CLAUDE.md`                | The Kubernetes side: the chart, the values of the services, the tasks of the local cluster |
| `flows/*.md`                      | A specific user scenario                                                                   |

Rules for specific parts of the code live in `rules/` and load automatically when matching files are read.

Every project and sub-project (each service, the client, `libs/common`, `tests/e2e`) has the same shape: its own `mise.toml` with the tools it needs (0049), a short `CLAUDE.md` (what it is, its status, how to run and test it, a table of its rules, local specifics) and its details in its own `.claude/rules/*.md`. The `paths` of such a rule are relative to the folder of that project, and the rule loads when a file it describes is opened.

## General rules

- No imports between service folders. Services interact only through HTTP APIs and Kafka events.
- Integration events are published only through the outbox, in the same transaction as the data change.
- Event and job handlers are idempotent.
- Configuration comes only from environment variables. Logs are structured and go to stdout.
- Names in code match `architecture/glossary.md`. A new term goes into the glossary first.
- One responsibility of mise tasks: `check` is static checks and `test` is tests, and neither runs the other's commands.
- Everything is run through mise tasks (`mise run check`, `test`, `format`; the root tasks run one project or all of them). A Python service's dependencies are managed with uv in that service's own project.
