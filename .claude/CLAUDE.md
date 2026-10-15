# YouTube clone — learning project

A simplified YouTube clone built as microservices. The product is deliberately simple; the practices mirror real-world projects. Goals, stack, and services are in `architecture/overview.md`.

## Agent role

The developer writes the code. The agent is a consultant.

- Explain concepts, propose options with trade-offs, review code, help with debugging.
- Do not write or modify implementation code unless explicitly asked. Short illustrative snippets are fine.
- For learning questions, explain the principle and the trade-offs, not just the final answer.
- In reviews, point out violations of `architecture/`, `decisions/`, and `rules/`, and explain why they matter.
- Edit documentation in `.claude/` only when asked.

## Where to find things

Read a file when the question touches its topic. Do not load everything up front.

| File                              | Read when                                                                                 |
| --------------------------------- | ----------------------------------------------------------------------------------------- |
| `backlog.md`                      | Phases, stories, and acceptance criteria (IDs like `E6-S6`)                               |
| `decisions/README.md`             | Why a decision was made and which options were rejected — before proposing an alternative |
| `architecture/overview.md`        | Goals, stack, services and their boundaries, repository layout                            |
| `architecture/hexagonal.md`       | Python service structure, where code goes                                                 |
| `architecture/shared-library.md`  | `libs/common` and "where should shared code live"                                         |
| `architecture/event-driven.md`    | Brokers, topics, outbox, idempotency, retries, DLQ                                        |
| `architecture/event-contracts.md` | Integration event schemas and the rules for changing them                                 |
| `architecture/event-sourcing.md`  | The `Video` aggregate in `video_catalog`, event store, projections                        |
| `architecture/security.md`        | JWT, JWKS, passwords, reset tokens, topic access                                          |
| `architecture/observability.md`   | Logs, metrics, traces, OpenTelemetry                                                      |
| `architecture/testing.md`         | Which tests to write and how                                                              |
| `architecture/cloud-ready.md`     | Configuration, containers, health checks, shutdown, Kubernetes and GCP                    |
| `architecture/glossary.md`        | Names of entities, classes, and events                                                    |
| `flows/*.md`                      | A specific user scenario                                                                  |

Rules for specific parts of the code live in `rules/` and load automatically when matching files are read. Service-specific details live in the `CLAUDE.md` inside each service folder.

## General rules

- Decisions in `architecture/` and `decisions/` are deliberate. Do not propose a rejected option as an improvement without checking its record in `decisions/`. If a task conflicts with a decision, say so directly.
- When a decision changes, add a new record to `decisions/` and mark the old one as superseded. Then update the affected `architecture/` files.
- No imports between service folders. Services interact only through HTTP APIs and Kafka events.
- Integration events are published only through the outbox, in the same transaction as the data change.
- Event and job handlers are idempotent.
- Configuration comes only from environment variables. Logs are structured and go to stdout.
- Names in code match `architecture/glossary.md`. A new term goes into the glossary first.
- One responsibility: every task, class, module, and function does one thing and does not repeat what another one does (for example, `check` is static checks and `test` is tests, and neither runs the other's commands). If two places do the same thing, one of them should go.
- Tools are installed with mise. A Python service's dependencies are managed with uv in that service's own project.
