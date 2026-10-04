# 0020. Per-service Compose files and a Postgres per service

**Status:** accepted · **Date:** 2026-10-05

## Context

Services own their data and must be able to move out of the monorepo (0001). Local infrastructure runs in Docker Compose. The development machine has enough memory for many small containers, and the goal of the project is to practise how real systems are built.

## Options

- One root `docker-compose.yml` with everything, including one shared Postgres server with a database and a user per service.
- One root file with shared infrastructure; each service has its own `compose.yml` (the service and its own Postgres), included from the root.
- A fully separate Compose project per service, started by hand.

## Decision

The second option. The root `docker-compose.yml` defines infrastructure shared by several services (Kafka, Schema Registry, RabbitMQ, MinIO, Mailpit, OTel Collector, Grafana stack) and `include`s each service's `compose.yml`. A service that stores relational data gets its own Postgres container in its own `compose.yml`.

Services do not rely on startup order across files: they retry connections on start, and `/ready` answers 503 until their dependencies are available, as it will in Kubernetes.

## Consequences

- A service's run configuration moves with it if it leaves the monorepo.
- More containers (one Postgres per service) and more ports; acceptable on the target machine, measured with `docker stats`.
- Ports and names must be unique across included files; the port table is kept consistent by hand (and with the Bruno environment).
- `include` needs Compose 2.20 or newer. References between services of different files (`depends_on`) are avoided; check this limit on the installed version.
- The outbox in `common` (E2-S3) works against a service's own database, so it must not assume a shared server.
