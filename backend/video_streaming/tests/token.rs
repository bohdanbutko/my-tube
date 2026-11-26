mod support;

use base64::Engine;
use base64::engine::general_purpose::URL_SAFE_NO_PAD;
use jsonwebtoken::{Algorithm, EncodingKey, Header, encode};
use serde_json::{Value, json};
use std::sync::Arc;
use std::time::Duration;
use support::keys::{PRIVATE_PEM_A, PRIVATE_PEM_B};
use support::{
    ACCOUNT, AUDIENCE, FakeAuth, FakeClock, ISSUER, good_claims, key_a, key_b, sign, token,
    unix_now,
};
use video_streaming::jwks::JwksClient;
use video_streaming::token::{Principal, TokenError, TokenVerifier, bearer_token};

async fn verifier_with(keys: Vec<Value>) -> (TokenVerifier, FakeAuth) {
    let auth = FakeAuth::start(keys).await;
    let jwks = JwksClient::new(auth.url.clone(), reqwest::Client::new());
    (TokenVerifier::new(Arc::new(jwks), ISSUER, AUDIENCE), auth)
}

fn invalid(result: Result<Principal, TokenError>) -> bool {
    matches!(result, Err(TokenError::Invalid(_)))
}

#[tokio::test]
async fn a_valid_token_gives_the_account_it_belongs_to() {
    let (verifier, _auth) = verifier_with(vec![key_a()]).await;

    let principal = verifier.verify(&token(&good_claims())).await.unwrap();

    assert_eq!(principal.account_id.to_string(), ACCOUNT);
}

#[tokio::test]
async fn many_tokens_are_verified_without_asking_auth_each_time() {
    let (verifier, auth) = verifier_with(vec![key_a()]).await;

    for _ in 0..20 {
        verifier.verify(&token(&good_claims())).await.unwrap();
    }

    assert_eq!(auth.requests(), 1);
}

#[tokio::test]
async fn a_token_signed_after_a_key_rotation_is_accepted() {
    let auth = FakeAuth::start(vec![key_a()]).await;
    let clock = FakeClock::new();
    let jwks = JwksClient::with_settings(
        auth.url.clone(),
        reqwest::Client::new(),
        Duration::from_secs(300),
        Duration::from_secs(30),
        clock.reader(),
    );
    let verifier = TokenVerifier::new(Arc::new(jwks), ISSUER, AUDIENCE);
    verifier.verify(&token(&good_claims())).await.unwrap();

    auth.publish(vec![key_a(), key_b()]);
    clock.advance(Duration::from_secs(31));
    let from_the_new_key = sign(Some("key-b"), PRIVATE_PEM_B, &good_claims());

    assert!(verifier.verify(&from_the_new_key).await.is_ok());
}

#[tokio::test]
async fn a_token_that_expired_a_moment_ago_is_still_accepted_for_the_sake_of_the_clocks() {
    let (verifier, _auth) = verifier_with(vec![key_a()]).await;
    let claims = json!({"sub": ACCOUNT, "iss": ISSUER, "aud": AUDIENCE, "exp": unix_now() - 5});

    assert!(verifier.verify(&token(&claims)).await.is_ok());
}

#[tokio::test]
async fn a_token_with_wrong_claims_is_rejected() {
    let (verifier, _auth) = verifier_with(vec![key_a()]).await;
    let cases = [
        (
            "expired long ago",
            json!({"sub": ACCOUNT, "iss": ISSUER, "aud": AUDIENCE, "exp": unix_now() - 3600}),
        ),
        (
            "another issuer",
            json!({"sub": ACCOUNT, "iss": "someone-else", "aud": AUDIENCE, "exp": unix_now() + 900}),
        ),
        (
            "no issuer",
            json!({"sub": ACCOUNT, "aud": AUDIENCE, "exp": unix_now() + 900}),
        ),
        (
            "another audience",
            json!({"sub": ACCOUNT, "iss": ISSUER, "aud": "another-application", "exp": unix_now() + 900}),
        ),
        (
            "no audience",
            json!({"sub": ACCOUNT, "iss": ISSUER, "exp": unix_now() + 900}),
        ),
        (
            "no expiry",
            json!({"sub": ACCOUNT, "iss": ISSUER, "aud": AUDIENCE}),
        ),
        (
            "no subject",
            json!({"iss": ISSUER, "aud": AUDIENCE, "exp": unix_now() + 900}),
        ),
        (
            "subject is not an id",
            json!({"sub": "not-an-id", "iss": ISSUER, "aud": AUDIENCE, "exp": unix_now() + 900}),
        ),
    ];

    for (what, claims) in cases {
        assert!(
            invalid(verifier.verify(&token(&claims)).await),
            "{what} was accepted"
        );
    }
}

#[tokio::test]
async fn a_token_signed_by_another_key_is_rejected_even_with_a_known_key_id() {
    let (verifier, _auth) = verifier_with(vec![key_a()]).await;

    let forged = sign(Some("key-a"), PRIVATE_PEM_B, &good_claims());

    assert!(invalid(verifier.verify(&forged).await));
}

#[tokio::test]
async fn a_token_with_an_unknown_key_id_or_none_is_rejected() {
    let (verifier, _auth) = verifier_with(vec![key_a()]).await;

    assert!(invalid(
        verifier
            .verify(&sign(Some("nobody"), PRIVATE_PEM_A, &good_claims()))
            .await
    ));
    assert!(invalid(
        verifier
            .verify(&sign(None, PRIVATE_PEM_A, &good_claims()))
            .await
    ));
}

#[tokio::test]
async fn tokens_that_choose_their_own_algorithm_are_rejected() {
    let (verifier, _auth) = verifier_with(vec![key_a()]).await;
    let encode_part = |value: Value| URL_SAFE_NO_PAD.encode(value.to_string());

    let unsigned = format!(
        "{}.{}.",
        encode_part(json!({"alg": "none", "typ": "JWT", "kid": "key-a"})),
        encode_part(good_claims())
    );
    // the public key used as a shared secret: the classic trick against a verifier that trusts the header
    let mut header = Header::new(Algorithm::HS256);
    header.kid = Some("key-a".into());
    let public_key_as_secret = encode(
        &header,
        &good_claims(),
        &EncodingKey::from_secret(support::keys::PUBLIC_X_A.as_bytes()).unwrap(),
    )
    .unwrap();

    assert!(invalid(verifier.verify(&unsigned).await));
    assert!(invalid(verifier.verify(&public_key_as_secret).await));
}

#[tokio::test]
async fn something_that_is_not_a_token_is_rejected() {
    let (verifier, _auth) = verifier_with(vec![key_a()]).await;

    for garbage in ["", "not a token", "a.b.c", "....", "eyJhbGciOiJFUzI1NiJ9"] {
        assert!(
            invalid(verifier.verify(garbage).await),
            "{garbage:?} was accepted"
        );
    }
}

#[tokio::test]
async fn when_the_keys_cannot_be_had_at_all_it_is_not_the_fault_of_the_token() {
    let (verifier, auth) = verifier_with(vec![key_a()]).await;
    auth.go_down();

    let result = verifier.verify(&token(&good_claims())).await;

    assert!(matches!(result, Err(TokenError::KeysUnavailable(_))));
}

#[test]
fn the_token_is_taken_from_the_authorization_header() {
    assert_eq!(bearer_token(Some("Bearer abc.def")).unwrap(), "abc.def");
    assert_eq!(bearer_token(Some("bearer  abc.def ")).unwrap(), "abc.def"); // the scheme is case-insensitive
}

#[test]
fn a_header_without_a_bearer_token_is_rejected() {
    for header in [
        None,
        Some(""),
        Some("Bearer"),
        Some("Bearer "),
        Some("Basic abc"),
        Some("abc.def"),
    ] {
        assert!(
            matches!(bearer_token(header), Err(TokenError::Invalid(_))),
            "{header:?} was accepted"
        );
    }
}
