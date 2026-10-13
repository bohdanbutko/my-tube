# 0024. Local observability stack: separate Grafana components with data in RustFS

**Status:** accepted · **Date:** 2026-10-13

## Context

Decision 0014 chose OpenTelemetry, an OTel Collector, and the Grafana stack locally, and `observability.md` said an all-in-one container is enough. The goal of the project is to practise how real systems are built, so the local stack should keep the same seams as a production one: services know only the collector, and the backends can be replaced without touching them.

## Options

- `grafana/otel-lgtm`: one container with Grafana, Loki, Tempo, Prometheus, and its own embedded collector. Simplest, but the collector configuration is not ours, and the pieces cannot be studied or replaced one by one.
- A standalone collector in front of separate Loki, Tempo, Prometheus, and Grafana containers.
- Elastic stack, Jaeger, SigNoz, or a cloud or SaaS backend: possible, equivalent from the services' point of view, not needed locally.

## Decision

The second option, all components pinned to exact versions:

- OTel Collector (`contrib`): receives OTLP and routes logs to Loki (OTLP), traces to Tempo (OTLP gRPC), and metrics to an exporter that Prometheus scrapes. Its configuration is ours, in `infra/otel/`.
- Loki and Tempo keep their data in RustFS buckets (`loki`, `tempo`), created by `mise run storage-buckets`. Tempo runs in single-binary mode: Tempo 3 needs a Kafka-compatible queue only in its distributed mode.
- Prometheus keeps its data on a local volume and scrapes the collector, Loki, and Tempo. Metrics are pulled, not pushed to Prometheus over OTLP.
- Grafana is provisioned from files: the data sources are linked (a log's `trace_id` opens the trace in Tempo, a span opens its logs in Loki, exemplars open traces).
- Retention: logs 7 days, traces 3 days, metrics 15 days.

## Consequences

- Services send telemetry only to the collector; moving to Google Cloud Observability changes the collector exporters and nothing else.
- Loki and Tempo exit at start when their bucket is missing, so the storage and its buckets are created first (see the README).
- Loki, Tempo, and the collector images have no shell: a `busybox` binary is copied into them (`dockerfile_inline`) so that Compose healthchecks work.
- The `up` metric of the collector target shows the health of the collector, not of the services behind it.
- How service logs reach Loki (OTLP from the SDK or collection of stdout) is decided together with the instrumentation in `common` (E2-S5).
- Configuration keys of the collector and of Tempo 3 change between versions, so they are checked against the documentation of the pinned version.
