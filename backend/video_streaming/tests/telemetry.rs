mod support;

use axum::body::Body;
use axum::http::{Request, StatusCode};
use opentelemetry::trace::TracerProvider as _;
use opentelemetry_sdk::trace::{InMemorySpanExporter, SdkTracerProvider};
use serde_json::Value;
use std::io::Write;
use std::sync::{Arc, Mutex};
use support::{AUDIENCE, ISSUER};
use tower::ServiceExt;
use tracing_subscriber::fmt::MakeWriter;
use video_streaming::app::router;
use video_streaming::jwks::JwksClient;
use video_streaming::settings::Settings;
use video_streaming::storage::ObjectStore;
use video_streaming::telemetry;
use video_streaming::token::TokenVerifier;

/// What the logs wrote, to read back.
#[derive(Clone, Default)]
struct Lines(Arc<Mutex<Vec<u8>>>);

impl Write for Lines {
    fn write(&mut self, buffer: &[u8]) -> std::io::Result<usize> {
        self.0.lock().unwrap().extend_from_slice(buffer);
        Ok(buffer.len())
    }
    fn flush(&mut self) -> std::io::Result<()> {
        Ok(())
    }
}

impl<'a> MakeWriter<'a> for Lines {
    type Writer = Lines;
    fn make_writer(&'a self) -> Lines {
        self.clone()
    }
}

impl Lines {
    fn json(&self) -> Vec<Value> {
        let text = String::from_utf8(self.0.lock().unwrap().clone()).unwrap();
        text.lines()
            .map(|line| serde_json::from_str(line).unwrap())
            .collect()
    }
}

/// A subscriber that keeps its spans and its log lines in memory, as the real one sends them out.
fn observed() -> (
    InMemorySpanExporter,
    Lines,
    tracing::subscriber::DefaultGuard,
) {
    let exporter = InMemorySpanExporter::default();
    let provider = SdkTracerProvider::builder()
        .with_simple_exporter(exporter.clone())
        .build();
    let lines = Lines::default();
    let subscriber = telemetry::subscriber(
        "video-streaming",
        lines.clone(),
        Some(provider.tracer("test")),
    );
    telemetry::use_w3c_propagation();
    (
        exporter,
        lines,
        tracing::subscriber::set_default(subscriber),
    )
}

fn app() -> axum::Router {
    let settings = Settings {
        bind_address: "127.0.0.1:0".parse().unwrap(),
        cors_origins: vec![],
        jwks_url: "http://127.0.0.1:1/jwks.json".into(),
        jwt_issuer: ISSUER.into(),
        jwt_audience: AUDIENCE.into(),
        storage_endpoint: "http://127.0.0.1:1".into(),
        storage_access_key: "access".into(),
        storage_secret_key: "secret".into(),
        buckets: vec!["processed-videos".into()],
        max_streams: 8,
        stream_timeout: std::time::Duration::from_secs(60),
    };
    let jwks = JwksClient::new(settings.jwks_url.clone(), reqwest::Client::new());
    let verifier = Arc::new(TokenVerifier::new(Arc::new(jwks), ISSUER, AUDIENCE));
    let store = ObjectStore::new("http://127.0.0.1:1", "access", "secret");
    router(&settings, verifier, Arc::new(store))
}

const TRACE_ID: &str = "0af7651916cd43dd8448eb211c80319c";
const CALLER_SPAN_ID: &str = "b7ad6b7169203331";

async fn ask(path: &str, traceparent: Option<&str>) -> StatusCode {
    let mut request = Request::get(path);
    if let Some(value) = traceparent {
        request = request.header("traceparent", value);
    }
    app()
        .oneshot(request.body(Body::empty()).unwrap())
        .await
        .unwrap()
        .status()
}

#[tokio::test]
async fn a_request_is_a_span_that_continues_the_trace_of_its_caller_and_says_how_it_ended() {
    let (exporter, _lines, _guard) = observed();
    let traceparent = format!("00-{TRACE_ID}-{CALLER_SPAN_ID}-01");

    let status = ask("/files/processed-videos/v/master.m3u8", Some(&traceparent)).await;

    assert_eq!(status, StatusCode::UNAUTHORIZED);
    let spans = exporter.get_finished_spans().unwrap();
    let [span] = spans.as_slice() else {
        panic!("one span for one request, got {}", spans.len());
    };
    assert_eq!(span.span_context.trace_id().to_string(), TRACE_ID);
    assert_eq!(span.parent_span_id.to_string(), CALLER_SPAN_ID);
    let attribute = |name: &str| {
        span.attributes
            .iter()
            .find(|kv| kv.key.as_str() == name)
            .map(|kv| kv.value.to_string())
    };
    assert_eq!(attribute("http.request.method").as_deref(), Some("GET"));
    assert_eq!(
        attribute("url.path").as_deref(),
        Some("/files/processed-videos/v/master.m3u8")
    );
    assert_eq!(
        attribute("http.response.status_code").as_deref(),
        Some("401")
    );
}

#[tokio::test]
async fn a_request_without_a_caller_starts_a_trace_of_its_own() {
    let (exporter, _lines, _guard) = observed();

    ask("/files/processed-videos/v/master.m3u8", None).await;

    let spans = exporter.get_finished_spans().unwrap();
    assert_eq!(spans.len(), 1);
    assert_eq!(spans[0].parent_span_id.to_string(), "0000000000000000");
}

#[tokio::test]
async fn the_health_checks_make_no_spans() {
    let (exporter, _lines, _guard) = observed();

    assert_eq!(ask("/health", None).await, StatusCode::OK);
    assert_eq!(ask("/ready", None).await, StatusCode::SERVICE_UNAVAILABLE);

    assert!(exporter.get_finished_spans().unwrap().is_empty());
}

#[tokio::test]
async fn a_log_line_is_json_with_the_fields_of_the_other_services_and_the_ids_of_its_trace() {
    let (exporter, lines, _guard) = observed();

    ask("/files/processed-videos/v/master.m3u8", None).await; // logs, inside the span of the request
    tracing::info!(video = "v", "outside of a request");

    let spans = exporter.get_finished_spans().unwrap();
    let logged = lines.json();
    let inside = logged
        .iter()
        .find(|line| line.get("trace_id").is_some())
        .expect("a line written while the request was served");
    assert_eq!(
        inside["trace_id"],
        spans[0].span_context.trace_id().to_string()
    );
    assert_eq!(
        inside["span_id"],
        spans[0].span_context.span_id().to_string()
    );
    assert_eq!(inside["service"], "video-streaming");
    assert!(
        inside["event"].is_string()
            && inside["level"].is_string()
            && inside["timestamp"].is_string()
    );

    let outside = logged.last().unwrap();
    assert_eq!(outside["event"], "outside of a request");
    assert_eq!(outside["level"], "info");
    assert_eq!(outside["video"], "v");
    assert!(outside.get("trace_id").is_none());
}
