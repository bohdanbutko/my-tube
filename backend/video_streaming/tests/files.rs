mod support;

use axum::body::Body;
use axum::http::{Request, Response, StatusCode, header};
use http_body_util::BodyExt;
use std::sync::Arc;
use support::storage::{self, PROCESSED, RAW};
use support::{AUDIENCE, FakeAuth, ISSUER, good_claims, key_a, token};
use tower::ServiceExt;
use video_streaming::app::router;
use video_streaming::jwks::JwksClient;
use video_streaming::settings::Settings;
use video_streaming::storage::ObjectStore;
use video_streaming::token::TokenVerifier;

const PLAYLIST: &str = "#EXTM3U\n#EXT-X-VERSION:3\n";

fn settings(jwks_url: &str, storage_endpoint: &str) -> Settings {
    Settings {
        bind_address: "127.0.0.1:0".parse().unwrap(),
        cors_origins: vec![],
        jwks_url: jwks_url.into(),
        jwt_issuer: ISSUER.into(),
        jwt_audience: AUDIENCE.into(),
        storage_endpoint: storage_endpoint.into(),
        storage_access_key: storage::ACCESS_KEY.into(),
        storage_secret_key: storage::SECRET_KEY.into(),
        buckets: vec![PROCESSED.into()],
        max_streams: 8,
        stream_timeout: std::time::Duration::from_secs(60),
    }
}

struct Service {
    app: axum::Router,
    _auth: FakeAuth,
}

async fn service_at(storage_endpoint: &str) -> Service {
    service_limited(storage_endpoint, 8).await
}

async fn service_limited(storage_endpoint: &str, max_streams: usize) -> Service {
    service_with(storage_endpoint, max_streams, None).await
}

async fn service_with(
    storage_endpoint: &str,
    max_streams: usize,
    storage_timeout: Option<std::time::Duration>,
) -> Service {
    let auth = FakeAuth::start(vec![key_a()]).await;
    let settings = Settings {
        max_streams,
        ..settings(&auth.url, storage_endpoint)
    };
    let jwks = JwksClient::new(auth.url.clone(), reqwest::Client::new());
    let verifier = Arc::new(TokenVerifier::new(Arc::new(jwks), ISSUER, AUDIENCE));
    let mut store = ObjectStore::new(
        &settings.storage_endpoint,
        &settings.storage_access_key,
        settings.storage_secret_key.expose(),
    );
    if let Some(timeout) = storage_timeout {
        store = store.with_timeout(timeout);
    }
    let store = Arc::new(store);
    Service {
        app: router(&settings, verifier, store),
        _auth: auth,
    }
}

async fn service() -> Service {
    service_at(storage::endpoint()).await
}

impl Service {
    async fn get(&self, path: &str, extra: &[(&str, &str)]) -> Response<Body> {
        let mut request = Request::get(path).header(
            header::AUTHORIZATION,
            format!("Bearer {}", token(&good_claims())),
        );
        for (name, value) in extra {
            request = request.header(*name, *value);
        }
        self.app
            .clone()
            .oneshot(request.body(Body::empty()).unwrap())
            .await
            .unwrap()
    }
}

async fn bytes(response: Response<Body>) -> Vec<u8> {
    response
        .into_body()
        .collect()
        .await
        .unwrap()
        .to_bytes()
        .to_vec()
}

fn header_of(response: &Response<Body>, name: header::HeaderName) -> &str {
    response.headers()[name].to_str().unwrap()
}

#[tokio::test]
async fn a_manifest_is_served_whole_with_its_type_and_a_short_private_cache() {
    storage::put(
        PROCESSED,
        "v1/hls/master.m3u8",
        "application/vnd.apple.mpegurl",
        PLAYLIST.into(),
    )
    .await;

    let response = service()
        .await
        .get("/files/processed-videos/v1/hls/master.m3u8", &[])
        .await;

    assert_eq!(response.status(), StatusCode::OK);
    assert_eq!(
        header_of(&response, header::CONTENT_TYPE),
        "application/vnd.apple.mpegurl"
    );
    assert_eq!(
        header_of(&response, header::CONTENT_LENGTH),
        PLAYLIST.len().to_string()
    );
    assert_eq!(header_of(&response, header::ACCEPT_RANGES), "bytes");
    assert_eq!(
        header_of(&response, header::CACHE_CONTROL),
        "private, max-age=60"
    );
    assert!(response.headers().contains_key(header::ETAG));
    assert_eq!(bytes(response).await, PLAYLIST.as_bytes());
}

#[tokio::test]
async fn when_the_service_already_sends_as_many_files_as_it_may_the_answer_is_a_503() {
    storage::put(
        PROCESSED,
        "v1/hls/master.m3u8",
        "application/vnd.apple.mpegurl",
        PLAYLIST.into(),
    )
    .await;

    let response = service_limited(storage::endpoint(), 0)
        .await
        .get("/files/processed-videos/v1/hls/master.m3u8", &[])
        .await;

    assert_eq!(response.status(), StatusCode::SERVICE_UNAVAILABLE);
    assert_eq!(header_of(&response, header::RETRY_AFTER), "1");
}

#[tokio::test]
async fn a_storage_that_takes_the_connection_and_never_answers_is_a_503_and_keeps_no_place() {
    let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
    let address = format!("http://{}", listener.local_addr().unwrap());
    tokio::spawn(async move {
        let mut held = vec![];
        loop {
            held.push(listener.accept().await.unwrap());
        }
    });
    let service = service_with(&address, 1, Some(std::time::Duration::from_millis(300))).await;

    for _ in 0..2 {
        let response = service
            .get("/files/processed-videos/v1/preview.jpg", &[])
            .await;

        assert_eq!(response.status(), StatusCode::SERVICE_UNAVAILABLE);
        // the second one is not turned away for want of a place: the first gave its place back
        assert_eq!(
            String::from_utf8(bytes(response).await).unwrap(),
            r#"{"detail":"the file cannot be had now"}"#
        );
    }
}

#[tokio::test]
async fn a_segment_and_a_preview_never_change_so_their_cache_says_so() {
    storage::put(
        PROCESSED,
        "v2/hls/360p/segment_00000.ts",
        "video/mp2t",
        vec![7; 100],
    )
    .await;
    storage::put(PROCESSED, "v2/preview.jpg", "image/jpeg", vec![1; 10]).await;
    let service = service().await;

    for path in ["v2/hls/360p/segment_00000.ts", "v2/preview.jpg"] {
        let response = service
            .get(&format!("/files/processed-videos/{path}"), &[])
            .await;
        assert_eq!(response.status(), StatusCode::OK, "{path}");
        assert_eq!(
            header_of(&response, header::CACHE_CONTROL),
            "private, max-age=31536000, immutable",
            "{path}"
        );
    }
}

#[tokio::test]
async fn a_big_file_comes_through_whole() {
    let big: Vec<u8> = (0..6 * 1024 * 1024).map(|i| (i % 251) as u8).collect();
    storage::put(
        PROCESSED,
        "v3/hls/1080p/segment_00000.ts",
        "video/mp2t",
        big.clone(),
    )
    .await;

    let response = service()
        .await
        .get("/files/processed-videos/v3/hls/1080p/segment_00000.ts", &[])
        .await;

    assert_eq!(bytes(response).await, big);
}

#[tokio::test]
async fn a_part_of_a_file_is_a_206_with_the_range_it_is() {
    storage::put(
        PROCESSED,
        "v4/hls/360p/segment_00000.ts",
        "video/mp2t",
        (0..100u8).collect(),
    )
    .await;

    let response = service()
        .await
        .get(
            "/files/processed-videos/v4/hls/360p/segment_00000.ts",
            &[("range", "bytes=10-19")],
        )
        .await;

    assert_eq!(response.status(), StatusCode::PARTIAL_CONTENT);
    assert_eq!(
        header_of(&response, header::CONTENT_RANGE),
        "bytes 10-19/100"
    );
    assert_eq!(header_of(&response, header::CONTENT_LENGTH), "10");
    assert_eq!(bytes(response).await, (10..20u8).collect::<Vec<_>>());
}

#[tokio::test]
async fn a_range_beyond_the_end_of_the_file_is_a_416() {
    storage::put(PROCESSED, "v5/preview.jpg", "image/jpeg", vec![1; 10]).await;

    let response = service()
        .await
        .get(
            "/files/processed-videos/v5/preview.jpg",
            &[("range", "bytes=500-600")],
        )
        .await;

    assert_eq!(response.status(), StatusCode::RANGE_NOT_SATISFIABLE);
}

#[tokio::test]
async fn a_file_the_browser_already_has_is_a_304_without_a_body() {
    storage::put(PROCESSED, "v6/preview.jpg", "image/jpeg", vec![1; 10]).await;
    let service = service().await;
    let first = service
        .get("/files/processed-videos/v6/preview.jpg", &[])
        .await;
    let etag = header_of(&first, header::ETAG).to_string();

    let again = service
        .get(
            "/files/processed-videos/v6/preview.jpg",
            &[("if-none-match", &etag)],
        )
        .await;

    assert_eq!(again.status(), StatusCode::NOT_MODIFIED);
    assert!(bytes(again).await.is_empty());
}

#[tokio::test]
async fn what_is_not_there_or_not_to_be_served_is_a_404_and_nothing_more_is_said() {
    storage::put(RAW, "v7/source", "video/mp4", vec![9; 10]).await; // it exists, in a bucket that is not served
    let service = service().await;
    let cases = [
        ("a missing key", "/files/processed-videos/v7/nothing.ts"),
        ("the raw bucket", "/files/raw-videos/v7/source"),
        (
            "a way out of the folder",
            "/files/processed-videos/v7/../../raw-videos/v7/source",
        ),
        (
            "the same, as an encoded path",
            "/files/processed-videos/%2e%2e/raw-videos/v7/source",
        ),
        ("a bucket without a key", "/files/processed-videos"),
    ];

    for (what, path) in cases {
        let response = service.get(path, &[]).await;
        assert_eq!(response.status(), StatusCode::NOT_FOUND, "{what}");
        assert!(
            !String::from_utf8(bytes(response).await)
                .unwrap()
                .contains("9999"),
            "{what}"
        );
    }
}

#[tokio::test]
async fn without_a_token_no_file_is_given_even_if_it_exists() {
    storage::put(PROCESSED, "v8/preview.jpg", "image/jpeg", vec![1; 10]).await;
    let service = service().await;

    let response = service
        .app
        .clone()
        .oneshot(
            Request::get("/files/processed-videos/v8/preview.jpg")
                .body(Body::empty())
                .unwrap(),
        )
        .await
        .unwrap();

    assert_eq!(response.status(), StatusCode::UNAUTHORIZED);
}

#[tokio::test]
async fn when_the_storage_is_down_a_file_is_a_503_and_the_service_is_not_ready() {
    let service = service_at("http://127.0.0.1:1").await;

    let file = service
        .get("/files/processed-videos/v9/preview.jpg", &[])
        .await;
    let ready = service.get("/ready", &[]).await;

    assert_eq!(file.status(), StatusCode::SERVICE_UNAVAILABLE);
    assert_eq!(ready.status(), StatusCode::SERVICE_UNAVAILABLE);
}

#[tokio::test]
async fn when_the_storage_is_up_the_service_is_ready() {
    let ready = service().await.get("/ready", &[]).await;

    assert_eq!(ready.status(), StatusCode::OK);
}
