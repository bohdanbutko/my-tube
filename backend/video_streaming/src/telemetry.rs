//! Traces and logs as the Python services send them (decision 0033): spans over OTLP to the collector, and one JSON
//! object per line on stdout with the fields the collector reads (`level`, `trace_id`, `span_id`).

use axum::http::{HeaderMap, Request, Response};
use opentelemetry::global;
use opentelemetry::propagation::Extractor;
use opentelemetry::trace::{TraceContextExt, TracerProvider as _};
use opentelemetry_otlp::{Protocol, SpanExporter, WithExportConfig};
use opentelemetry_sdk::Resource;
use opentelemetry_sdk::propagation::TraceContextPropagator;
use opentelemetry_sdk::trace::{SdkTracer, SdkTracerProvider};
use serde_json::{Map, Value};
use std::fmt;
use std::time::Duration;
use tracing::field::{Field, Visit};
use tracing::span::{Id, Record};
use tracing::{Event, Span, Subscriber};
use tracing_opentelemetry::OpenTelemetrySpanExt;
use tracing_subscriber::fmt::format::{FormatEvent, FormatFields, Writer};
use tracing_subscriber::fmt::time::{FormatTime, SystemTime};
use tracing_subscriber::fmt::{FmtContext, MakeWriter};
use tracing_subscriber::layer::Context;
use tracing_subscriber::layer::SubscriberExt;
use tracing_subscriber::registry::LookupSpan;
use tracing_subscriber::{EnvFilter, Layer, Registry};

/// The health checks run every few seconds: they would flood the traces.
const NOT_TRACED: [&str; 2] = ["/health", "/ready"];

/// Takes the trace of the caller from the `traceparent` header (the W3C standard, as the Python services do).
pub fn use_w3c_propagation() {
    global::set_text_map_propagator(TraceContextPropagator::new());
}

struct Headers<'a>(&'a HeaderMap);

impl Extractor for Headers<'_> {
    fn get(&self, key: &str) -> Option<&str> {
        self.0.get(key).and_then(|value| value.to_str().ok())
    }

    fn keys(&self) -> Vec<&str> {
        self.0.keys().map(|name| name.as_str()).collect()
    }
}

/// The span of a request. It continues the trace of the caller when there is one and starts a new trace otherwise.
pub fn request_span<B>(request: &Request<B>) -> Span {
    let path = request.uri().path();
    if NOT_TRACED.contains(&path) {
        return Span::none();
    }
    let route = if path.starts_with("/files/") {
        "/files/{*path}"
    } else {
        path
    };
    let span = tracing::info_span!(
        "request",
        otel.name = format!("{} {route}", request.method()),
        otel.kind = "server",
        http.request.method = %request.method(),
        url.path = %path,
        http.response.status_code = tracing::field::Empty,
        otel.status_code = tracing::field::Empty,
        trace_id = tracing::field::Empty,
        span_id = tracing::field::Empty,
    );
    let caller = global::get_text_map_propagator(|propagator| {
        propagator.extract(&Headers(request.headers()))
    });
    // A request that has no caller has nothing to continue: the span stays the start of a new trace.
    if caller.span().span_context().is_valid() {
        let _ = span.set_parent(caller);
    }
    // The logs of the request carry these (`IdsLayer` keeps them for the formatter, which cannot ask the span itself).
    let context = span.context();
    let span_context = context.span().span_context().clone();
    if span_context.is_valid() {
        span.record("trace_id", span_context.trace_id().to_string());
        span.record("span_id", span_context.span_id().to_string());
    }
    span
}

/// What the request ended with: the status, and an error for the server's own faults.
pub fn record_response<B>(response: &Response<B>, _latency: Duration, span: &Span) {
    let status = response.status();
    span.record("http.response.status_code", status.as_u16());
    if status.is_server_error() {
        span.record("otel.status_code", "ERROR");
    }
}

/// The logs of the service: one JSON object per line, the way `structlog` writes them in the Python services.
struct JsonLine {
    service: String,
}

struct Collect<'a>(&'a mut Map<String, Value>);

impl Visit for Collect<'_> {
    fn record_str(&mut self, field: &Field, value: &str) {
        self.0.insert(field.name().into(), value.into());
    }
    fn record_i64(&mut self, field: &Field, value: i64) {
        self.0.insert(field.name().into(), value.into());
    }
    fn record_u64(&mut self, field: &Field, value: u64) {
        self.0.insert(field.name().into(), value.into());
    }
    fn record_bool(&mut self, field: &Field, value: bool) {
        self.0.insert(field.name().into(), value.into());
    }
    fn record_debug(&mut self, field: &Field, value: &dyn fmt::Debug) {
        self.0
            .insert(field.name().into(), format!("{value:?}").into());
    }
}

impl<S, N> FormatEvent<S, N> for JsonLine
where
    S: Subscriber + for<'a> LookupSpan<'a>,
    N: for<'w> FormatFields<'w> + 'static,
{
    fn format_event(
        &self,
        ctx: &FmtContext<'_, S, N>,
        mut writer: Writer<'_>,
        event: &Event<'_>,
    ) -> fmt::Result {
        let mut fields = Map::new();
        event.record(&mut Collect(&mut fields));
        let mut line = Map::new();
        line.insert(
            "event".into(),
            fields.remove("message").unwrap_or_else(|| "".into()),
        );
        line.insert(
            "level".into(),
            event.metadata().level().as_str().to_lowercase().into(),
        );
        let mut timestamp = String::new();
        SystemTime.format_time(&mut Writer::new(&mut timestamp))?;
        line.insert("timestamp".into(), timestamp.into());
        line.insert("service".into(), self.service.clone().into());
        let ids = ctx
            .event_scope()
            .into_iter()
            .flat_map(|scope| scope.from_root())
            .filter_map(|span| span.extensions().get::<Ids>().cloned())
            .last();
        if let Some(Ids {
            trace_id: Some(trace_id),
            span_id: Some(span_id),
        }) = ids
        {
            line.insert("trace_id".into(), trace_id.into());
            line.insert("span_id".into(), span_id.into());
        }
        line.extend(fields);
        writeln!(writer, "{}", Value::Object(line))
    }
}

/// The ids of the trace of a span, as the span recorded them.
#[derive(Clone, Default)]
struct Ids {
    trace_id: Option<String>,
    span_id: Option<String>,
}

struct IdsVisitor<'a>(&'a mut Ids);

impl Visit for IdsVisitor<'_> {
    fn record_str(&mut self, field: &Field, value: &str) {
        match field.name() {
            "trace_id" => self.0.trace_id = Some(value.into()),
            "span_id" => self.0.span_id = Some(value.into()),
            _ => {}
        }
    }
    fn record_debug(&mut self, _field: &Field, _value: &dyn fmt::Debug) {}
}

/// Keeps the ids a span records in its extensions, where the formatter of the logs finds them (the formatter cannot ask
/// the span itself: while it runs, the subscriber is busy).
struct IdsLayer;

impl<S> Layer<S> for IdsLayer
where
    S: Subscriber + for<'a> LookupSpan<'a>,
{
    fn on_record(&self, id: &Id, values: &Record<'_>, ctx: Context<'_, S>) {
        if let Some(span) = ctx.span(id) {
            let mut extensions = span.extensions_mut();
            if extensions.get_mut::<Ids>().is_none() {
                extensions.insert(Ids::default());
            }
            if let Some(ids) = extensions.get_mut::<Ids>() {
                values.record(&mut IdsVisitor(ids));
            }
        }
    }
}

/// The subscriber of the service: the logs to `writer`, and the spans through `tracer` when there is one.
pub fn subscriber<W>(
    service: &str,
    writer: W,
    tracer: Option<SdkTracer>,
) -> impl Subscriber + Send + Sync + 'static
where
    W: for<'w> MakeWriter<'w> + Send + Sync + 'static,
{
    let logs = tracing_subscriber::fmt::layer()
        .event_format(JsonLine {
            service: service.into(),
        })
        .with_writer(writer);
    let spans = tracer.map(|tracer| tracing_opentelemetry::layer().with_tracer(tracer));
    let filter = EnvFilter::try_from_default_env().unwrap_or_else(|_| EnvFilter::new("info"));
    // The filter is on top of the layers, so a span that is filtered out is not sent either.
    Registry::default()
        .with(spans)
        .with(IdsLayer)
        .with(logs)
        .with(filter)
}

/// Holds the exporter of the spans until the program ends; `shutdown` sends what is still waiting.
pub struct Telemetry {
    provider: Option<SdkTracerProvider>,
}

impl Telemetry {
    pub fn shutdown(self) {
        if let Some(provider) = self.provider {
            let _ = provider.shutdown();
        }
    }
}

/// Sets up the logs and, when `OTEL_EXPORTER_OTLP_ENDPOINT` is set, the export of the spans. The standard `OTEL_*`
/// variables configure it (`OTEL_SERVICE_NAME`, `OTEL_EXPORTER_OTLP_ENDPOINT`). It must be called outside of the runtime
/// of tokio: the exporter makes a blocking HTTP client, which tokio does not allow inside the runtime.
pub fn init(default_service: &str) -> Telemetry {
    use_w3c_propagation();
    let service = std::env::var("OTEL_SERVICE_NAME").unwrap_or_else(|_| default_service.into());
    let provider = std::env::var("OTEL_EXPORTER_OTLP_ENDPOINT")
        .ok()
        .and_then(|_| exporter(&service));
    let tracer = provider
        .as_ref()
        .map(|provider| provider.tracer("video_streaming"));
    tracing::subscriber::set_global_default(subscriber(&service, std::io::stdout, tracer))
        .expect("the logs are set up once");
    Telemetry { provider }
}

fn exporter(service: &str) -> Option<SdkTracerProvider> {
    let exporter = SpanExporter::builder()
        .with_http()
        .with_protocol(Protocol::HttpBinary)
        .build()
        .ok()?;
    Some(
        SdkTracerProvider::builder()
            .with_batch_exporter(exporter)
            .with_resource(
                Resource::builder()
                    .with_service_name(service.to_string())
                    .build(),
            )
            .build(),
    )
}
