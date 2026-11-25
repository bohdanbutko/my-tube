from datetime import UTC, datetime, timedelta
from uuid import uuid7

from auth.domain.password_reset_token import PasswordResetToken
from auth.domain.refresh_token import hash_secret

NOW = datetime(2026, 11, 25, 12, 0, tzinfo=UTC)
LIFETIME = timedelta(minutes=30)


def test_an_issued_token_keeps_only_the_hash_of_its_secret_and_lives_for_the_lifetime():
    token, secret = PasswordResetToken.issue(uuid7(), NOW, LIFETIME)

    assert token.token_hash == hash_secret(secret)
    assert secret not in repr(token)
    assert (token.created_at, token.expires_at, token.used_at) == (NOW, NOW + LIFETIME, None)


def test_two_tokens_have_two_secrets():
    account = uuid7()

    assert PasswordResetToken.issue(account, NOW, LIFETIME)[1] != PasswordResetToken.issue(account, NOW, LIFETIME)[1]


def test_a_token_is_usable_until_the_moment_it_expires_and_not_after_it_was_used():
    token, _ = PasswordResetToken.issue(uuid7(), NOW, LIFETIME)

    assert token.is_usable(NOW + LIFETIME - timedelta(seconds=1))
    assert not token.is_usable(NOW + LIFETIME)  # at that moment it is already too late
    assert not PasswordResetToken(
        token.id, token.account_id, token.token_hash, NOW, token.expires_at, used_at=NOW
    ).is_usable(NOW)
