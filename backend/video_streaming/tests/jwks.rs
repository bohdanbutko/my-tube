mod support;

use std::time::Duration;
use support::{FakeAuth, FakeClock, key_a, key_b};
use video_streaming::jwks::{JwksClient, KeyError};

const TTL: Duration = Duration::from_secs(300);
const MIN_REFETCH: Duration = Duration::from_secs(30);

fn client(auth: &FakeAuth, clock: &FakeClock) -> JwksClient {
    JwksClient::with_settings(
        auth.url.clone(),
        reqwest::Client::new(),
        TTL,
        MIN_REFETCH,
        clock.reader(),
    )
}

#[tokio::test]
async fn requests_that_arrive_together_share_one_fetch() {
    let (auth, clock) = (FakeAuth::start(vec![key_a()]).await, FakeClock::new());
    let jwks = client(&auth, &clock);

    let answers = futures_join_ten(&jwks).await;

    assert!(answers.iter().all(|a| a.is_ok()));
    assert_eq!(auth.requests(), 1);
}

async fn futures_join_ten(jwks: &JwksClient) -> Vec<Result<(), KeyError>> {
    let ask = || async { jwks.key_for("key-a").await.map(|_| ()) };
    let (a, b, c, d, e, f, g, h, i, j) = tokio::join!(
        ask(),
        ask(),
        ask(),
        ask(),
        ask(),
        ask(),
        ask(),
        ask(),
        ask(),
        ask()
    );
    vec![a, b, c, d, e, f, g, h, i, j]
}

#[tokio::test]
async fn a_known_key_is_not_asked_for_again_until_the_ttl_has_passed() {
    let (auth, clock) = (FakeAuth::start(vec![key_a()]).await, FakeClock::new());
    let jwks = client(&auth, &clock);

    jwks.key_for("key-a").await.unwrap();
    clock.advance(TTL - Duration::from_secs(1));
    jwks.key_for("key-a").await.unwrap();
    assert_eq!(auth.requests(), 1);

    clock.advance(Duration::from_secs(2));
    jwks.key_for("key-a").await.unwrap();
    assert_eq!(auth.requests(), 2);
}

#[tokio::test]
async fn a_key_that_appears_later_is_found_by_asking_again() {
    let (auth, clock) = (FakeAuth::start(vec![key_a()]).await, FakeClock::new());
    let jwks = client(&auth, &clock);
    assert!(matches!(
        jwks.key_for("key-b").await,
        Err(KeyError::Unknown)
    ));

    auth.publish(vec![key_a(), key_b()]); // auth rotated its key
    clock.advance(MIN_REFETCH + Duration::from_secs(1));

    assert!(jwks.key_for("key-b").await.is_ok());
    assert_eq!(auth.requests(), 2);
}

#[tokio::test]
async fn made_up_key_ids_cannot_make_the_service_hammer_auth() {
    let (auth, clock) = (FakeAuth::start(vec![key_a()]).await, FakeClock::new());
    let jwks = client(&auth, &clock);

    for number in 0..100 {
        assert!(matches!(
            jwks.key_for(&format!("made-up-{number}")).await,
            Err(KeyError::Unknown)
        ));
        clock.advance(Duration::from_millis(100));
    }

    assert_eq!(auth.requests(), 1);
}

#[tokio::test]
async fn when_auth_is_down_the_keys_already_known_keep_working() {
    let (auth, clock) = (FakeAuth::start(vec![key_a()]).await, FakeClock::new());
    let jwks = client(&auth, &clock);
    jwks.key_for("key-a").await.unwrap();

    auth.go_down();
    clock.advance(TTL + Duration::from_secs(1));

    assert!(jwks.key_for("key-a").await.is_ok());
    assert_eq!(auth.requests(), 2); // it did try
}

#[tokio::test]
async fn when_auth_is_down_and_no_key_is_known_the_error_says_so() {
    let (auth, clock) = (FakeAuth::start(vec![key_a()]).await, FakeClock::new());
    auth.go_down();

    let answer = client(&auth, &clock).key_for("key-a").await;

    assert!(matches!(answer, Err(KeyError::Unavailable(_))));
}
