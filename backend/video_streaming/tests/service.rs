mod support;

use axum::body::Body;
use axum::http::{Method, Request, StatusCode, header};
use http_body_util::BodyExt;
use std::sync::Arc;
use support::{AUDIENCE, FakeAuth, ISSUER, good_claims, key_a, token};
use tower::ServiceExt;
use video_streaming::app::router;
use video_streaming::jwks::JwksClient;
use video_streaming::settings::Settings;
use video_streaming::storage::ObjectStore;
use video_streaming::token::TokenVerifier;

fn settings(origins: &[&str]) -> Settings {
    Settings {
        bind_address: "127.0.0.1:0".parse().unwrap(),
        cors_origins: origins.iter().map(|o| o.to_string()).collect(),
        jwks_url: "http://127.0.0.1:1/jwks.json".into(),
        jwt_issuer: ISSUER.into(),
        jwt_audience: AUDIENCE.into(),
        storage_endpoint: "http://127.0.0.1:1".into(),
        storage_access_key: "access".into(),
        storage_secret_key: "secret".into(),
        buckets: vec!["processed-videos".into()],
        max_streams: 8,
        stream_timeout: std::time::Duration::from_secs(60),
    }
}

fn verifier(jwks_url: &str) -> Arc<TokenVerifier> {
    let jwks = JwksClient::new(jwks_url.to_string(), reqwest::Client::new());
    Arc::new(TokenVerifier::new(Arc::new(jwks), ISSUER, AUDIENCE))
}

fn app(settings: &Settings) -> axum::Router {
    let store = ObjectStore::new(
        &settings.storage_endpoint,
        &settings.storage_access_key,
        settings.storage_secret_key.expose(),
    );
    router(settings, verifier(&settings.jwks_url), Arc::new(store))
}

async fn get(path: &str) -> (StatusCode, String) {
    let response = app(&settings(&[]))
        .oneshot(Request::get(path).body(Body::empty()).unwrap())
        .await
        .unwrap();
    let status = response.status();
    let body = response.into_body().collect().await.unwrap().to_bytes();
    (status, String::from_utf8(body.to_vec()).unwrap())
}

#[tokio::test]
async fn health_says_ok() {
    let (status, body) = get("/health").await;

    assert_eq!(status, StatusCode::OK);
    assert_eq!(body, r#"{"status":"ok"}"#);
}

async fn preflight(origins: &[&str], origin: &str) -> axum::http::Response<Body> {
    app(&settings(origins))
        .oneshot(
            Request::builder()
                .method(Method::OPTIONS)
                .uri("/files/processed-videos/v/hls/master.m3u8")
                .header(header::ORIGIN, origin)
                .header(header::ACCESS_CONTROL_REQUEST_METHOD, "GET")
                .header(
                    header::ACCESS_CONTROL_REQUEST_HEADERS,
                    "authorization,range",
                )
                .body(Body::empty())
                .unwrap(),
        )
        .await
        .unwrap()
}

#[tokio::test]
async fn the_browser_of_an_allowed_origin_may_send_the_token_and_ask_for_a_range() {
    let response = preflight(&["http://localhost:5173"], "http://localhost:5173").await;

    let headers = response.headers();
    assert_eq!(
        headers[header::ACCESS_CONTROL_ALLOW_ORIGIN],
        "http://localhost:5173"
    );
    let allowed = headers[header::ACCESS_CONTROL_ALLOW_HEADERS]
        .to_str()
        .unwrap()
        .to_lowercase();
    assert!(
        allowed.contains("authorization") && allowed.contains("range"),
        "{allowed}"
    );
}

#[tokio::test]
async fn another_origin_gets_no_permission() {
    let response = preflight(&["http://localhost:5173"], "http://evil.test").await;

    assert!(
        response
            .headers()
            .get(header::ACCESS_CONTROL_ALLOW_ORIGIN)
            .is_none()
    );
}

async fn files_request(
    authorization: Option<String>,
    jwks_url: &str,
) -> axum::http::Response<Body> {
    let mut request = Request::get("/files/processed-videos/v/hls/master.m3u8");
    if let Some(value) = authorization {
        request = request.header(header::AUTHORIZATION, value);
    }
    let settings = Settings {
        jwks_url: jwks_url.into(),
        ..settings(&[])
    };
    app(&settings)
        .oneshot(request.body(Body::empty()).unwrap())
        .await
        .unwrap()
}

#[tokio::test]
async fn a_request_for_a_file_without_a_token_is_a_401_that_asks_for_a_bearer_token() {
    let auth = FakeAuth::start(vec![key_a()]).await;

    let response = files_request(None, &auth.url).await;

    assert_eq!(response.status(), StatusCode::UNAUTHORIZED);
    assert_eq!(response.headers()[header::WWW_AUTHENTICATE], "Bearer");
}

#[tokio::test]
async fn a_request_for_a_file_with_a_bad_token_is_a_401() {
    let auth = FakeAuth::start(vec![key_a()]).await;

    for bad in ["Bearer not-a-token", "Basic abc", "Bearer"] {
        let response = files_request(Some(bad.into()), &auth.url).await;
        assert_eq!(response.status(), StatusCode::UNAUTHORIZED, "{bad}");
        assert_eq!(response.headers()[header::WWW_AUTHENTICATE], "Bearer");
    }
}

#[tokio::test]
async fn every_refused_token_gets_the_same_short_text_that_tells_nothing_of_the_check() {
    let auth = FakeAuth::start(vec![key_a()]).await;
    let valid = token(&good_claims());
    let tampered = format!("{}x", valid); // the signature no longer matches: the library says `InvalidSignature`
    let refused = [
        None,
        Some("Bearer not-a-token".to_string()),
        Some(format!("Bearer {tampered}")),
    ];

    for authorization in refused {
        let response = files_request(authorization.clone(), &auth.url).await;
        let body = response.into_body().collect().await.unwrap().to_bytes();
        assert_eq!(
            body.as_ref(),
            br#"{"detail":"the token is not valid"}"#,
            "{authorization:?}"
        );
    }
}

#[tokio::test]
async fn when_the_keys_of_auth_cannot_be_had_it_is_a_503_not_a_401() {
    let auth = FakeAuth::start(vec![key_a()]).await;
    auth.go_down();

    let response =
        files_request(Some(format!("Bearer {}", token(&good_claims()))), &auth.url).await;

    assert_eq!(response.status(), StatusCode::SERVICE_UNAVAILABLE);
}
