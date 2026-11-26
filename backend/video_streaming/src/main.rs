use std::process::ExitCode;
use std::sync::Arc;
use std::time::Duration;
use tokio::io::{AsyncReadExt, AsyncWriteExt};
use tokio::net::{TcpListener, TcpStream};
use video_streaming::app::router;
use video_streaming::jwks::JwksClient;
use video_streaming::settings::Settings;
use video_streaming::storage::ObjectStore;
use video_streaming::telemetry;
use video_streaming::token::TokenVerifier;

const JWKS_TIMEOUT: Duration = Duration::from_secs(3); // a request must not wait long for the keys of auth

/// The logs and the export of the spans are set up before the runtime of tokio starts (the exporter makes a blocking HTTP
/// client, which cannot be made inside it), and the spans that are still waiting are sent when the program ends.
fn main() -> ExitCode {
    let telemetry = telemetry::init("video-streaming");
    let code = tokio::runtime::Runtime::new()
        .expect("the runtime of tokio")
        .block_on(run());
    telemetry.shutdown();
    code
}

async fn run() -> ExitCode {
    let settings = match Settings::from_env() {
        Ok(settings) => settings,
        Err(error) => {
            tracing::error!(problem = %error.0, "the settings are wrong");
            return ExitCode::FAILURE;
        }
    };
    if std::env::args().nth(1).as_deref() == Some("healthcheck") {
        return healthcheck(&settings).await;
    }

    let listener = match TcpListener::bind(settings.bind_address).await {
        Ok(listener) => listener,
        Err(error) => {
            tracing::error!(%error, address = %settings.bind_address, "cannot listen");
            return ExitCode::FAILURE;
        }
    };
    tracing::info!(address = %settings.bind_address, "listening");
    let http = reqwest::Client::builder()
        .timeout(JWKS_TIMEOUT)
        .build()
        .expect("the HTTP client of the keys");
    let jwks = Arc::new(JwksClient::new(settings.jwks_url.clone(), http));
    let verifier = Arc::new(TokenVerifier::new(
        jwks,
        settings.jwt_issuer.clone(),
        settings.jwt_audience.clone(),
    ));
    let store = Arc::new(ObjectStore::new(
        &settings.storage_endpoint,
        &settings.storage_access_key,
        settings.storage_secret_key.expose(),
    ));
    match axum::serve(listener, router(&settings, verifier, store))
        .with_graceful_shutdown(shutdown_signal())
        .await
    {
        Ok(()) => ExitCode::SUCCESS,
        Err(error) => {
            tracing::error!(%error, "the server stopped");
            ExitCode::FAILURE
        }
    }
}

/// The healthcheck of the container: the image has no curl, so the binary asks itself.
async fn healthcheck(settings: &Settings) -> ExitCode {
    let port = settings.bind_address.port();
    let ask = async {
        let mut stream = TcpStream::connect(("127.0.0.1", port)).await.ok()?;
        stream
            .write_all(b"GET /health HTTP/1.0\r\n\r\n")
            .await
            .ok()?;
        let mut answer = String::new();
        stream.read_to_string(&mut answer).await.ok()?;
        answer.starts_with("HTTP/1.0 200").then_some(())
    };
    match tokio::time::timeout(Duration::from_secs(2), ask).await {
        Ok(Some(())) => ExitCode::SUCCESS,
        _ => ExitCode::FAILURE,
    }
}

async fn shutdown_signal() {
    let ctrl_c = async {
        tokio::signal::ctrl_c()
            .await
            .expect("cannot wait for Ctrl-C")
    };
    let terminate = async {
        tokio::signal::unix::signal(tokio::signal::unix::SignalKind::terminate())
            .expect("cannot wait for SIGTERM")
            .recv()
            .await;
    };
    tokio::select! { _ = ctrl_c => {}, _ = terminate => {} }
    tracing::info!("stopping");
}
