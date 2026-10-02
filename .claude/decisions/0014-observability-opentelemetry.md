# 0014. Observability with OpenTelemetry

**Status:** accepted · **Date:** 2026-10-02

## Context

In an event-driven system, one video's journey crosses several services and two brokers. We need to see it end to end.

## Options

- Backends: the Grafana stack (Loki, Tempo, Prometheus, Grafana), Jaeger + Prometheus + Grafana, SigNoz.
- Correlation ID: a custom mechanism or OpenTelemetry trace context.

## Decision

OpenTelemetry SDK, OTel Collector, and the Grafana stack locally. The correlation ID is the trace context: `trace_id` on every log line, context propagated in message headers.

## Consequences

- Service code is independent of the backend. Moving to GCP only changes the collector exporter (Telemetry API over OTLP).
- One setup in `common` for every Python service.
