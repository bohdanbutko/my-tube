---
paths:
  - "src/telemetry.rs"
  - "src/main.rs"
  - "src/app.rs"
  - "tests/telemetry.rs"
---

# Traces and logs (E7-S4)

The same shape as the Python services (`mytube_common.observability`, decision 0033), written again because `common` is not available here (0039). The collector reads it, and Grafana shows it next to their traces.

- **A request is a span** (`telemetry::request_span`, on the `TraceLayer` of `app::router`): `GET /files/{*path}` with `http.request.method`, `url.path`, and `http.response.status_code` (`record_response`; a 5xx is an error). It continues the trace of the caller when the request has a `traceparent` header (W3C, `use_w3c_propagation`) and starts a trace otherwise. `/health` and `/ready` make no spans: they run every few seconds.
- **The logs** are one JSON object per line on stdout with `event`, `level` (lowercase), `timestamp`, `service`, and the fields of the event, and, inside a request, `trace_id` and `span_id`, as `structlog` writes them: the collector turns those into the severity and the trace context that link a log line to its trace in Grafana. The request span records its ids (`IdsLayer` keeps them for the formatter, which cannot ask the span itself: while a formatter runs, the subscriber is busy and `Span::current()` is empty).
- **The export** (`telemetry::init`) is over OTLP/HTTP to `OTEL_EXPORTER_OTLP_ENDPOINT`, with the batch processor; without the variable only the logs are set up. `init` runs before the runtime of tokio starts (the exporter makes a blocking HTTP client, which tokio does not allow inside the runtime), and `shutdown` sends the spans that are still waiting when the program ends.
- **Tests** (`tests/telemetry.rs`) keep the spans and the log lines in memory (`telemetry::subscriber` takes the writer and the tracer): the trace of the caller is continued, a request without a caller starts one, the health checks make no spans, and a log line carries the ids of its span.
- A 401 is logged at `warn` with the reason (the client gets the same reason in the answer; shortening it is idea I-20).
