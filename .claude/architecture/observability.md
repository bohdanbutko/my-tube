# Observability

The standard is **OpenTelemetry**. Services are instrumented with the OTel SDK and send telemetry over OTLP to an **OTel Collector**, which forwards it to a backend. Service code does not know where the data goes: moving between local and cloud only changes the collector configuration.

- **Locally:** the Grafana stack as separate containers — Loki (logs), Tempo (traces), Prometheus (metrics), Grafana (UI) — behind our own OTel Collector (decision 0024). Loki and Tempo keep their data in RustFS buckets. Retention: logs 7 days, traces 3 days, metrics 15 days.
- **In GCP (later):** the collector exports to Google Cloud Observability through the Telemetry API.

## Three signals

- **Logs:** structured (JSON, structlog), to stdout only, with `trace_id` and `span_id` on every line while a span is active. The collector reads the stdout of all containers from the Docker log files and gives each line the Compose service name; the services never talk to a log backend (decision 0033).
- **Traces:** end to end across HTTP, Kafka, and RabbitMQ. Trace context travels in message headers, so a single trace shows a video's whole journey: upload → `VideoUploaded` → transcoding job → ffmpeg → `VideoReady` → catalog → notification.
- **Metrics:**
  - HTTP RED metrics: request rate, errors, duration.
  - Kafka consumer lag.
  - RabbitMQ queue depth and DLQ sizes (RabbitMQ and Kafka DLQ topics).
  - Transcoding duration.
  - Unpublished outbox size: growth means event publishing is stuck.

## Correlation ID

There is no custom mechanism. Its role is played by OpenTelemetry trace context: it is propagated through HTTP and message headers, and `trace_id` is written on every log line. Logs and traces are linked by `trace_id`.

## Instrumentation

- **Python:** OTel setup lives in `common` (`setup_observability(app)`, called in the service's `bootstrap.py`; configured by the standard `OTEL_*` variables). Auto-instrumentation is used for FastAPI, Postgres drivers, HTTP clients, and Kafka and RabbitMQ clients.
- **Rust:** the `tracing` crate with an OpenTelemetry exporter.
