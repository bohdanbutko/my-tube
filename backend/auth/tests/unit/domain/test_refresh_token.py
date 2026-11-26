from datetime import UTC, datetime, timedelta
from uuid import uuid7

from auth.domain.refresh_token import RefreshToken
from auth.domain.secret import hash_secret

NOW = datetime(2026, 10, 20, 12, 0, 0, tzinfo=UTC)


def test_an_issued_token_keeps_only_the_hash_of_its_secret_and_expires_after_its_lifetime():
    account_id = uuid7()

    token, secret = RefreshToken.issue(account_id, NOW, timedelta(days=30))

    assert token.token_hash == hash_secret(secret)
    assert secret not in token.token_hash
    assert (token.account_id, token.created_at, token.revoked_at) == (account_id, NOW, None)
    assert token.expires_at == NOW + timedelta(days=30)


def test_every_secret_is_new_and_hard_to_guess():
    _, first = RefreshToken.issue(uuid7(), NOW, timedelta(days=1))
    _, second = RefreshToken.issue(uuid7(), NOW, timedelta(days=1))

    assert first != second
    assert len(first) >= 43  # 32 random bytes in url-safe base64


def test_a_token_is_usable_until_the_moment_it_expires_and_not_after_it_is_revoked():
    token, _ = RefreshToken.issue(uuid7(), NOW, timedelta(days=30))
    expiry = NOW + timedelta(days=30)

    assert token.is_usable(expiry - timedelta(seconds=1))
    assert not token.is_usable(expiry)  # the moment of expiry is already too late
    assert not token.revoke(NOW).is_usable(NOW)
    assert token.revoke(NOW).revoked_at == NOW
