use crate::settings::Settings;
use axum::http::{HeaderValue, Method, header};
use axum::routing::get;
use axum::{Json, Router};
use serde_json::{Value, json};
use std::time::Duration;
use tower_http::cors::{AllowOrigin, CorsLayer};

pub fn router(settings: &Settings) -> Router {
    Router::new()
        .route("/health", get(ok))
        .route("/ready", get(ok))
        .layer(cors(&settings.cors_origins))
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
