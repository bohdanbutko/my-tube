# 0033. Observability in common: explicit OpenTelemetry setup, structlog to stdout

**Status:** accepted · **Date:** 2026-10-15

## Context

E2-S5: a request to a service must appear in Grafana as a trace, and its logs must be found by `trace_id`. The stack is in place (0024); 0024 left open how service logs reach Loki.

## Options

Logs to Loki:

- The service writes JSON to stdout and the collector reads the container logs.
- The SDK exports logs over OTLP (and stdout stays).
- OTLP only.

Logging library: stdlib `logging` with a JSON formatter, structlog, loguru.

Instrumentation: the zero-code launcher (`opentelemetry-instrument`) or an explicit call in the service's composition root.

## Decision

- **Logs go to stdout only**, as JSON, one line per record. The collector reads the logs of **all** containers (`file_log` receiver, the Docker envelope parsed as JSON, then the line itself when it is JSON, with `trace_id`/`span_id` and `level` taken from it) and exports them to Loki over OTLP. Each Docker log driver line carries the Compose service name (the label `com.docker.compose.service`, requested with the `labels` log option), which becomes `service.name`, so the logs of the infrastructure containers are collected too. The logs of the collector itself are excluded, otherwise its export errors would feed themselves. The service never talks to a log backend; in Kubernetes the same receiver reads the node's pod logs.
- **structlog** on top of the stdlib `logging`: one formatter on the root logger renders the records of our code and of libraries (uvicorn, SQLAlchemy, confluent-kafka) the same way. Every line has `timestamp`, `level`, `event` (the message), `service`, and `trace_id` and `span_id` while a span is active.
- **Traces** go from the SDK to the collector over OTLP. The setup is **explicit**: `mytube_common.observability.setup_observability(app)` is called in the service's `bootstrap.py`; `domain` and `application` never import OpenTelemetry. The tracer provider is created per call and passed to the FastAPI instrumentor, so tests can use an in-memory exporter.
- **Configuration** is the standard `OTEL_*` variables (`OTEL_SERVICE_NAME`, `OTEL_EXPORTER_OTLP_ENDPOINT`, ...), read by the SDK; `common` adds none of its own.
- Metrics are not part of this step.

## Consequences

- The collector reads the Docker log files: it mounts `/var/lib/docker/containers` read-only and runs as root locally. On Docker Desktop the default log driver is `local`, which the receiver cannot read, so every service in Compose sets `logging: driver: json-file` (with rotation).
- The `container` operator of the collector expects Kubernetes paths, so the Docker envelope is parsed with a plain JSON parser. The service name comes from the Compose label; the lines of the infrastructure containers have no `trace_id` and no `level` field, Loki detects the level from the text.
- The infrastructure containers are chatty (Kafka most of all); with the local retention of 7 days this is acceptable, a single service can be quieted by its own log level.
- Logs reach Loki a moment later than with OTLP (the file is polled).
- A log line contains only what the service writes: secrets and personal data must not be logged (`security.md`).
- Trace context in Kafka headers is a separate step (E2-S9).
