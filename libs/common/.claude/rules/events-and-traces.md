---
paths:
  - "src/mytube_common/kafka/**"
  - "src/mytube_common/events/**"
  - "src/mytube_common/tracing.py"
  - "src/mytube_common/process.py"
  - "src/mytube_common/observability/**"
---

# Retries, dead letters, and the trace of an event

- **`RetryPolicy` (E2-S8)** is the optional `retry=` of `KafkaEventConsumer`. Without it a handler that fails stops the consumer and the event is delivered again after a restart (as before). With it: the handler is tried up to `max_attempts` times (a pause of `delay`, then twice as long, ...), and an event that still fails is sent to `<topic>.dlq` (the topic must exist: `infra/kafka/topics.yml`) as it came, with the headers `dlq_error`, `dlq_attempts`, `dlq_source_topic`, `dlq_source_partition`, `dlq_source_offset`, `dlq_consumer_group`, `dlq_time`; the consumer goes on with the next event. A message that cannot be read (no valid envelope, not Avro) goes there at once, without a retry. A policy is checked when it is made (0.14.1): at least one attempt, a delay that is not negative, and pauses that add up to at most `MAX_TOTAL_PAUSE` (120 s): the consumer sleeps between the attempts without polling, and the broker throws out of its group one that does not poll for five minutes.
- **An outage is not a poison.** An error that is an `OSError` (a lost connection, a timeout), a SQLAlchemy `OperationalError` or `InterfaceError`, or one of `RetryPolicy.transient` (a service names its own, for example a conflict that its own retries did not end) is raised and stops the consumer, so a database that is down for a minute does not empty the topic into the dead-letter topic. Sending a dead letter that fails stops the consumer too.
- **The trace context (E2-S9).** `EventEnvelope.traceparent` (W3C, one string; not part of the equality of two events) is the trace the event was made in: `EventEnvelope.create` takes it from the current span. It is a column of the outbox (`traceparent`; a service adds it with a migration when it moves to this version), a header of the Kafka message, and an attribute of the envelope that the consumer reads. `KafkaEventBroker.publish` makes a PRODUCER span (`<topic> publish`) in the trace of the event and passes that span on; `KafkaEventConsumer` runs the handler inside a CONSUMER span (`<type> process`) that continues it, so the request, the publishing, and the handling are one trace. A header that is not a `traceparent` is read as none.
- **The tracer** is the global provider of the process (`setup_observability` for an HTTP application sets it, `setup_tracing` for a process without one); a test gives its own with `tracer_provider=`. `run_process` is the main of such a process: logs, spans (sent when `OTEL_EXPORTER_OTLP_ENDPOINT` is set), SIGTERM and SIGINT, and the spans that are still waiting are sent at the end; `keep_running` starts a run again after an error.

# Metrics (E11-S2)

- **`setup_metrics()`** makes the meter provider of a process (sent to the collector every 15 seconds when `OTEL_EXPORTER_OTLP_ENDPOINT` is set); `setup_observability(app)` calls it for an HTTP service and `run_process` for the others. A test passes its own `metric_reader`.
- **HTTP (RED):** the FastAPI instrumentation measures every request as `http.server.duration` (the count is the rate, the status the errors, the buckets the duration). A view keeps only `http.method` and `http.status_code` on these: the address has ids in it, and every id would be a series of its own in Prometheus. The route template (`/videos/{video_id}`, one series per endpoint) is on the metrics of the new conventions, `http.server.request.duration` (0.13.0, I-46; `OTEL_SEMCONV_STABILITY_OPT_IN=http/dup` is set by default so both families are sent): `http_server_request_duration_seconds_*{http_route}`. The health checks are not measured.
- **Events:** `mytube.events.handled{topic,type,result}` (`handled`, `dead_lettered`) and `mytube.events.retried{topic,type}` of `KafkaEventConsumer`.
- **The outbox:** `mytube.outbox.unpublished`, a gauge with the number of events saved and not published yet, measured after every run of the publisher (a growing number means the broker is down).
- **The publisher itself (E14-S4, 0.11.0):** `mytube.outbox.oldest_unpublished_age` (how many seconds the oldest unpublished event has waited) and `mytube.outbox.last_run_age` (seconds since the loop of the publisher last went round). Both are worked out when read, so a publisher that hangs shows them growing instead of freezing. Each run also touches the file `OutboxPublisherConfig.heartbeat_file` (default `/tmp/outbox-publisher.alive`): a liveness probe looks at its age.
- **The retention of the outbox (0.14.0):** every `purge_interval` (1 hour) the publisher deletes the events that were published more than `retention` ago (`OutboxPublisher(retention=timedelta(days=7))`, `OutboxPublisherConfig.retention`; `None` keeps everything). An event that is not published is never deleted. Without it the table of every service grew for ever.
- In Prometheus these are `http_server_duration_milliseconds_*`, `mytube_events_handled_total`, `mytube_events_retried_total`, `mytube_outbox_unpublished`, `mytube_outbox_oldest_unpublished_age_seconds`, and `mytube_outbox_last_run_age_seconds`, with the service in the `service_name` label.

# The login to Kafka (E12-S7, 0.10.0)

`KafkaEventBroker`, `KafkaEventConsumer`, and the dead letters build their client configuration with `kafka.client_config(servers, settings)`, which adds the login of the environment: `KAFKA_SECURITY_PROTOCOL` (for example `SASL_PLAINTEXT`), `KAFKA_SASL_MECHANISM` (`SCRAM-SHA-512`), `KAFKA_SASL_USERNAME`, and `KAFKA_SASL_PASSWORD`. A process without `KAFKA_SECURITY_PROTOCOL` talks plain (Compose, the tests); a SASL protocol with a part of the login missing stops the process at start. The services do not know of it: the cluster gives every process its own user (`deploy/chart`, the ACLs of `values`), and the environment does the rest.

- `process.run_every(seconds, job)` runs a periodic job inside a service process (a task of the lifespan of an HTTP service) until it is cancelled; a job that fails is logged and runs again (0.13.0).
