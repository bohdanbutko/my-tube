use axum::body::Body;
use axum::http::{Method, Request, StatusCode, header};
use http_body_util::BodyExt;
use tower::ServiceExt;
use video_streaming::app::router;
use video_streaming::settings::Settings;

fn settings(origins: &[&str]) -> Settings {
    Settings {
        bind_address: "127.0.0.1:0".parse().unwrap(),
        cors_origins: origins.iter().map(|o| o.to_string()).collect(),
    }
}

async fn get(path: &str) -> (StatusCode, String) {
    let response = router(&settings(&[]))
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

#[tokio::test]
async fn ready_says_ok_while_the_service_has_no_dependencies() {
    let (status, body) = get("/ready").await;

    assert_eq!(status, StatusCode::OK);
    assert_eq!(body, r#"{"status":"ok"}"#);
}

async fn preflight(origins: &[&str], origin: &str) -> axum::http::Response<Body> {
    router(&settings(origins))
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
