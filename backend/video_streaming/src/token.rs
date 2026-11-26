use crate::jwks::{JwksClient, KeyError};
use jsonwebtoken::{Algorithm, Validation, decode, decode_header};
use serde::Deserialize;
use std::sync::Arc;
use thiserror::Error;
use uuid::Uuid;

const ALGORITHM: Algorithm = Algorithm::ES256; // fixed here, never read from the token: its header is chosen by whoever made it
const LEEWAY_SECONDS: u64 = 10; // for the clocks of two machines that do not agree to the second

#[derive(Debug, Error)]
pub enum TokenError {
    /// The token is not an access token issued by auth that is still valid: the answer is a 401.
    #[error("{0}")]
    Invalid(String),
    /// Auth could not be asked and no key is known yet. Not the fault of the token: the answer is a 503.
    #[error("{0}")]
    KeysUnavailable(String),
}

fn invalid(reason: impl ToString) -> TokenError {
    TokenError::Invalid(reason.to_string())
}

/// Who the token belongs to.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Principal {
    pub account_id: Uuid,
}

#[derive(Deserialize)]
struct Claims {
    sub: String,
}

/// Checks an access token of auth (0034) with the kept public keys, without calling auth for every token.
pub struct TokenVerifier {
    jwks: Arc<JwksClient>,
    issuer: String,
    audience: String,
}

impl TokenVerifier {
    pub fn new(
        jwks: Arc<JwksClient>,
        issuer: impl Into<String>,
        audience: impl Into<String>,
    ) -> Self {
        Self {
            jwks,
            issuer: issuer.into(),
            audience: audience.into(),
        }
    }

    pub async fn verify(&self, token: &str) -> Result<Principal, TokenError> {
        let header = decode_header(token).map_err(invalid)?;
        if header.alg != ALGORITHM {
            return Err(invalid("the token is not signed with ES256"));
        }
        let kid = header
            .kid
            .ok_or_else(|| invalid("the token has no key id"))?;
        let key = self.jwks.key_for(&kid).await.map_err(|error| match error {
            KeyError::Unknown => invalid("the token is signed with a key auth does not publish"),
            KeyError::Unavailable(problem) => TokenError::KeysUnavailable(problem),
        })?;

        let mut validation = Validation::new(ALGORITHM);
        validation.set_issuer(&[&self.issuer]);
        validation.set_audience(&[&self.audience]);
        validation.set_required_spec_claims(&["exp", "iss", "aud", "sub"]);
        validation.leeway = LEEWAY_SECONDS;

        let claims = decode::<Claims>(token, &key, &validation)
            .map_err(invalid)?
            .claims;
        let account_id = Uuid::parse_str(&claims.sub)
            .map_err(|_| invalid("the subject of the token is not an account id"))?;
        Ok(Principal { account_id })
    }
}

/// The token of an `Authorization: Bearer <token>` header (the scheme name is case-insensitive, RFC 9110).
pub fn bearer_token(authorization: Option<&str>) -> Result<&str, TokenError> {
    let (scheme, token) = authorization
        .unwrap_or("")
        .split_once(' ')
        .unwrap_or(("", ""));
    let token = token.trim();
    if scheme.eq_ignore_ascii_case("bearer") && !token.is_empty() {
        Ok(token)
    } else {
        Err(invalid("the request has no bearer token"))
    }
}
