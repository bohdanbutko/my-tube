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

## Metrics and the dashboard (E11-S2, E11-S3)

- **Where the numbers come from.** The services send their own over OTLP (`mytube_common.observability.setup_metrics`, 0.7.0): the requests (`http_server_duration_milliseconds_*`, by method and status, never by address; `http_server_request_duration_seconds_*` also by the route template, `http_route`, 0.13.0), what a consumer did with the events (`mytube_events_handled_total{result}`, `mytube_events_retried_total`), and the outbox (`mytube_outbox_unpublished`, the age of the oldest unpublished event `mytube_outbox_oldest_unpublished_age_seconds`, and the time since the publisher last went round `mytube_outbox_last_run_age_seconds`). Two alert rules (`infra/prometheus/alerts.yml`, shown in the Prometheus UI; nothing sends them anywhere yet) fire when that age is over 5 minutes or the last round over a minute ago. The publisher also touches `/tmp/outbox-publisher.alive` on every round, which is the liveness probe of its pod in Kubernetes (`heartbeatFile` in the values of a workload). The rest is scraped by Prometheus from the infrastructure: `kafka-exporter` (consumer lag, and the offsets of the topics, whose difference is the size of a `.dlq` topic) and the plugin `rabbitmq_prometheus` of the broker (`/metrics/detailed?family=queue_coarse_metrics`, the queues one by one).
- **The dashboard `my-tube: overview`** is a file (`infra/grafana/dashboards/overview.json`), loaded at start (`infra/grafana/provisioning/dashboards`); an edit in the UI is not kept. The top row answers "where is a video stuck": events not published (outbox), events waiting in Kafka (lag), jobs waiting for ffmpeg, jobs being transcoded, dead letters, and errors in the logs; below it the path of an event as graphs, and the rate, the errors, and the duration of the requests.

## The trace of a video (E2-S9, E11-S1)

An event is made inside a span (`EventEnvelope.create` takes its trace context), the outbox keeps it (`traceparent`), the publisher publishes inside a span of that trace and puts the context in the Kafka header, the consumer handles the event inside a span that continues it, and the job that goes to RabbitMQ carries it in its headers (a retry too). So one trace has the request of the upload (`video-uploading`), the publishing of `VideoUploaded` (`video-uploading-outbox-publisher`), its handling and the queueing of the job (`video-processing-consumer`), the transcoding (`video-processing-worker`), the publishing of `VideoReady` (`video-processing-outbox-publisher`), and its handling by `video-catalog-consumer` and `notification-consumer`. The end-to-end test `tests/e2e/specs/trace.spec.ts` checks it. Each of these processes needs `OTEL_EXPORTER_OTLP_ENDPOINT`: without it the spans exist (the logs have the ids) and go nowhere.
