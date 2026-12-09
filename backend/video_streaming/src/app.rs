use crate::authentication::AppState;
use crate::files;
use crate::limits::StreamLimits;
use crate::settings::Settings;
use crate::storage::ObjectStore;
use crate::telemetry;
use crate::token::TokenVerifier;
use axum::body::Body;
use axum::extract::State;
use axum::http::{HeaderValue, Method, StatusCode, header};
use axum::routing::get;
use axum::{Json, Router};
use serde_json::{Value, json};
use std::sync::Arc;
use std::time::Duration;
use tower_http::cors::{AllowOrigin, CorsLayer};
use tower_http::trace::TraceLayer;

pub fn router(
    settings: &Settings,
    verifier: Arc<TokenVerifier>,
    store: Arc<ObjectStore>,
) -> Router {
    Router::new()
        .route("/health", get(ok))
        .route("/ready", get(ready))
        .route("/files/{*path}", get(files::serve))
        .with_state(AppState {
            verifier,
            store,
            buckets: Arc::new(settings.buckets.clone()),
            limits: StreamLimits::new(settings.max_streams, settings.stream_timeout),
        })
        .layer(cors(&settings.cors_origins))
        .layer(
            TraceLayer::new_for_http()
                .make_span_with(telemetry::request_span::<Body>)
                .on_response(telemetry::record_response::<Body>),
        )
}

/// Ready when the storage answers: without it the service can serve nothing.
async fn ready(State(state): State<AppState>) -> (StatusCode, Json<Value>) {
    if state.store.is_up().await {
        (StatusCode::OK, Json(json!({"status": "ok"})))
    } else {
        (
            StatusCode::SERVICE_UNAVAILABLE,
            Json(json!({"status": "unavailable"})),
        )
    }
}

async fn ok() -> Json<Value> {
    Json(json!({"status": "ok"}))
}

fn cors(origins: &[String]) -> CorsLayer {
    // Settings has checked that every origin is a valid header value.
    let origins: Vec<HeaderValue> = origins
        .iter()
        .map(|o| HeaderValue::from_str(o).expect("checked"))
        .collect();
    CorsLayer::new()
        .allow_origin(AllowOrigin::list(origins))
        .allow_methods([Method::GET, Method::HEAD])
        .allow_headers([header::AUTHORIZATION, header::RANGE, header::IF_NONE_MATCH])
        .expose_headers([
            header::CONTENT_LENGTH,
            header::CONTENT_RANGE,
            header::ACCEPT_RANGES,
            header::ETAG,
        ])
        .max_age(Duration::from_secs(3600))
}
