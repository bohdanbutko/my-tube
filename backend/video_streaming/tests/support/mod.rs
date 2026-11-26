#![allow(dead_code)] // every test file uses its own part of this

pub mod keys;
pub mod storage;

use axum::extract::State;
use axum::http::StatusCode;
use axum::routing::get;
use axum::{Json, Router};
use jsonwebtoken::{Algorithm, EncodingKey, Header, encode};
use serde_json::{Value, json};
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

pub const ISSUER: &str = "mytube-auth";
pub const AUDIENCE: &str = "mytube";
pub const ACCOUNT: &str = "0191a0de-0000-7000-8000-0000000000aa";

pub fn jwk(kid: &str, x: &str, y: &str) -> Value {
    json!({"kty": "EC", "crv": "P-256", "alg": "ES256", "use": "sig", "kid": kid, "x": x, "y": y})
}

pub fn key_a() -> Value {
    jwk("key-a", keys::PUBLIC_X_A, keys::PUBLIC_Y_A)
}

pub fn key_b() -> Value {
    jwk("key-b", keys::PUBLIC_X_B, keys::PUBLIC_Y_B)
}

/// A stand-in for the `auth` service: it publishes the keys it is given and counts how often it was asked.
pub struct FakeAuth {
    pub url: String,
    state: Arc<AuthState>,
}

struct AuthState {
    keys: Mutex<Vec<Value>>,
    requests: AtomicUsize,
    down: AtomicBool,
}

impl FakeAuth {
    pub async fn start(keys: Vec<Value>) -> Self {
        let state = Arc::new(AuthState {
            keys: Mutex::new(keys),
            requests: AtomicUsize::new(0),
            down: AtomicBool::new(false),
        });
        let app = Router::new()
            .route("/jwks.json", get(serve_keys))
            .with_state(state.clone());
        let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
        let url = format!("http://{}/jwks.json", listener.local_addr().unwrap());
        tokio::spawn(async move { axum::serve(listener, app).await.unwrap() });
        Self { url, state }
    }

    pub fn requests(&self) -> usize {
        self.state.requests.load(Ordering::SeqCst)
    }

    pub fn publish(&self, keys: Vec<Value>) {
        *self.state.keys.lock().unwrap() = keys;
    }

    pub fn go_down(&self) {
        self.state.down.store(true, Ordering::SeqCst);
    }
}

async fn serve_keys(State(state): State<Arc<AuthState>>) -> Result<Json<Value>, StatusCode> {
    state.requests.fetch_add(1, Ordering::SeqCst);
    if state.down.load(Ordering::SeqCst) {
        return Err(StatusCode::SERVICE_UNAVAILABLE);
    }
    Ok(Json(json!({"keys": *state.keys.lock().unwrap()})))
}

/// A clock the test moves by hand, so that a cache of 300 seconds is tested without waiting for 300 seconds.
#[derive(Clone)]
pub struct FakeClock {
    now: Arc<Mutex<Instant>>,
}

impl FakeClock {
    pub fn new() -> Self {
        Self {
            now: Arc::new(Mutex::new(Instant::now())),
        }
    }

    pub fn advance(&self, by: Duration) {
        *self.now.lock().unwrap() += by;
    }

    pub fn reader(&self) -> impl Fn() -> Instant + Send + Sync + 'static {
        let now = self.now.clone();
        move || *now.lock().unwrap()
    }
}

pub fn unix_now() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap()
        .as_secs()
}

pub fn good_claims() -> Value {
    json!({"sub": ACCOUNT, "iss": ISSUER, "aud": AUDIENCE, "exp": unix_now() + 900})
}

pub fn sign(kid: Option<&str>, private_pem: &str, claims: &Value) -> String {
    let mut header = Header::new(Algorithm::ES256);
    header.kid = kid.map(str::to_string);
    encode(
        &header,
        claims,
        &EncodingKey::from_ec_pem(private_pem.as_bytes()).unwrap(),
    )
    .unwrap()
}

pub fn token(claims: &Value) -> String {
    sign(Some("key-a"), keys::PRIVATE_PEM_A, claims)
}
