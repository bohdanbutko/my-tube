use crate::limits::StreamLimits;
use crate::storage::ObjectStore;
use crate::token::{Principal, TokenError, TokenVerifier, bearer_token};
use axum::Json;
use axum::extract::FromRequestParts;
use axum::http::request::Parts;
use axum::http::{StatusCode, header};
use axum::response::{IntoResponse, Response};
use serde_json::json;
use std::sync::Arc;

#[derive(Clone)]
pub struct AppState {
    pub verifier: Arc<TokenVerifier>,
    pub store: Arc<ObjectStore>,
    pub buckets: Arc<Vec<String>>,
    pub limits: StreamLimits,
}

/// A handler that takes a `Principal` as an argument is only reached by a request with a valid token.
impl FromRequestParts<AppState> for Principal {
    type Rejection = TokenError;

    async fn from_request_parts(parts: &mut Parts, state: &AppState) -> Result<Self, TokenError> {
        let header = parts
            .headers
            .get(header::AUTHORIZATION)
            .and_then(|value| value.to_str().ok());
        state.verifier.verify(bearer_token(header)?).await
    }
}

impl IntoResponse for TokenError {
    fn into_response(self) -> Response {
        match self {
            // The reason names how the check is made, so it goes to the log and not to the caller.
            TokenError::Invalid(reason) => {
                tracing::warn!(%reason, "the token was refused");
                (
                    StatusCode::UNAUTHORIZED,
                    [(header::WWW_AUTHENTICATE, "Bearer")],
                    Json(json!({"detail": "the token is not valid"})),
                )
                    .into_response()
            }
            TokenError::KeysUnavailable(problem) => {
                tracing::error!(%problem, "the keys of auth cannot be had");
                (
                    StatusCode::SERVICE_UNAVAILABLE,
                    Json(json!({"detail": "the token cannot be checked now"})),
                )
                    .into_response()
            }
        }
    }
}
