use jsonwebtoken::DecodingKey;
use jsonwebtoken::jwk::JwkSet;
use std::collections::HashMap;
use std::sync::{Arc, RwLock};
use std::time::{Duration, Instant};
use thiserror::Error;
use tokio::sync::Mutex;

pub const DEFAULT_TTL: Duration = Duration::from_secs(300); // the same as the Cache-Control of the JWKS of auth
pub const DEFAULT_MIN_REFETCH: Duration = Duration::from_secs(30);

#[derive(Debug, Error)]
pub enum KeyError {
    #[error("no key of auth has this id: the token was not signed by auth")]
    Unknown,
    #[error("the keys of auth cannot be had: {0}")]
    Unavailable(String),
}

struct Cache {
    keys: HashMap<String, Arc<DecodingKey>>,
    fetched_at: Option<Instant>,
}

/// The public keys of auth (a JWKS), found by `kid` and kept, so that checking a token does not call auth.
///
/// The keys are fetched again when the TTL has passed, and when a token names a key nobody knows (auth rotated
/// its key), but not more often than `min_refetch`: tokens with made-up key ids must not turn into requests to
/// auth. When auth cannot be reached the keys already known stay in use.
pub struct JwksClient {
    url: String,
    http: reqwest::Client,
    ttl: Duration,
    min_refetch: Duration,
    clock: Box<dyn Fn() -> Instant + Send + Sync>,
    cache: RwLock<Cache>,
    // Whoever fetches holds this; the others wait for the turn and then find the keys already there.
    fetching: Mutex<()>,
}

impl JwksClient {
    pub fn new(url: String, http: reqwest::Client) -> Self {
        Self::with_settings(url, http, DEFAULT_TTL, DEFAULT_MIN_REFETCH, Instant::now)
    }

    /// A clock of your own is for tests: they move time by hand instead of waiting for it.
    pub fn with_settings(
        url: String,
        http: reqwest::Client,
        ttl: Duration,
        min_refetch: Duration,
        clock: impl Fn() -> Instant + Send + Sync + 'static,
    ) -> Self {
        Self {
            url,
            http,
            ttl,
            min_refetch,
            clock: Box::new(clock),
            cache: RwLock::new(Cache {
                keys: HashMap::new(),
                fetched_at: None,
            }),
            fetching: Mutex::new(()),
        }
    }

    pub async fn key_for(&self, kid: &str) -> Result<Arc<DecodingKey>, KeyError> {
        if let Some(key) = self.fresh_key(kid) {
            return Ok(key);
        }
        let _turn = self.fetching.lock().await;
        // Someone may have fetched while this request waited for its turn.
        if let Some(key) = self.fresh_key(kid) {
            return Ok(key);
        }
        if self.may_fetch() {
            self.fetch().await?;
        }
        self.known_key(kid).ok_or(KeyError::Unknown)
    }

    fn age(&self) -> Option<Duration> {
        let fetched_at = self.cache.read().unwrap().fetched_at?;
        Some((self.clock)().saturating_duration_since(fetched_at))
    }

    fn fresh_key(&self, kid: &str) -> Option<Arc<DecodingKey>> {
        let young = self.age().is_some_and(|age| age < self.ttl);
        if young { self.known_key(kid) } else { None }
    }

    fn known_key(&self, kid: &str) -> Option<Arc<DecodingKey>> {
        self.cache.read().unwrap().keys.get(kid).cloned()
    }

    fn may_fetch(&self) -> bool {
        self.age().is_none_or(|age| age >= self.min_refetch)
    }

    async fn fetch(&self) -> Result<(), KeyError> {
        let downloaded = self.download().await; // no lock is held while the network is waited for
        let mut cache = self.cache.write().unwrap();
        match downloaded {
            Ok(keys) => cache.keys = keys,
            Err(problem) if cache.keys.is_empty() => return Err(KeyError::Unavailable(problem)),
            Err(problem) => {
                tracing::warn!(%problem, "the keys of auth were not fetched, the known ones stay in use")
            }
        }
        cache.fetched_at = Some((self.clock)());
        Ok(())
    }

    async fn download(&self) -> Result<HashMap<String, Arc<DecodingKey>>, String> {
        let set: JwkSet = self
            .http
            .get(&self.url)
            .send()
            .await
            .and_then(|response| response.error_for_status())
            .map_err(|error| error.to_string())?
            .json()
            .await
            .map_err(|error| error.to_string())?;
        let mut keys = HashMap::new();
        for jwk in &set.keys {
            let Some(kid) = jwk.common.key_id.clone() else {
                continue;
            };
            match DecodingKey::from_jwk(jwk) {
                Ok(key) => {
                    keys.insert(kid, Arc::new(key));
                }
                Err(error) => tracing::warn!(%kid, %error, "a key of auth cannot be used"),
            }
        }
        Ok(keys)
    }
}
