from datetime import timedelta

import pytest
from in_memory import (
    NOW,
    PASSWORD,
    REFRESH_GRACE,
    REFRESH_LIFETIME,
    FakeAccessTokens,
    FakePasswordHasher,
    InMemoryDatabase,
    InMemoryUnitOfWork,
)

from auth.application.attempt_limits import (
    AttemptLimiter,
    CleanAttemptCounters,
    LimitedChangeEmail,
    LimitedChangePassword,
    LimitedLogin,
    LimitedPasswordReset,
    LimitedRefresh,
    LimitedRegisterAccount,
)
from auth.application.change_email import ChangeEmail
from auth.application.change_password import ChangePassword
from auth.application.errors import InvalidCredentials, InvalidRefreshToken, TooManyAttempts
from auth.application.login import Login, TokenPair
from auth.application.ports import Limit
from auth.application.refresh_access_token import RefreshAccessToken
from auth.application.register_account import RegisterAccount
from auth.application.request_password_reset import RequestPasswordReset

LIMIT = Limit(max_attempts=3, window=timedelta(minutes=10), lockout=timedelta(minutes=20))
ADA, HERE, ELSEWHERE = "ada@example.com", "203.0.113.7", "198.51.100.9"


class Clock:
    def __init__(self) -> None:
        self.now = NOW

    def __call__(self):
        return self.now

    def pass_time(self, by: timedelta) -> None:
        self.now += by


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def limiter(database: InMemoryDatabase, clock: Clock) -> AttemptLimiter:
    return AttemptLimiter(lambda: InMemoryUnitOfWork(database), clock)


@pytest.fixture
def limited_login(database: InMemoryDatabase, hasher: FakePasswordHasher, limiter: AttemptLimiter, clock: Clock):
    login = Login(lambda: InMemoryUnitOfWork(database), hasher, FakeAccessTokens(), clock, REFRESH_LIFETIME)
    return LimitedLogin(login, limiter, email_limit=LIMIT, address_limit=Limit(5, LIMIT.window, LIMIT.lockout))


@pytest.fixture(autouse=True)
async def ada(register_account: RegisterAccount, hasher: FakePasswordHasher):
    await register_account(ADA, PASSWORD)
    hasher.verifications = 0


async def fail_login(limited_login: LimitedLogin, times: int, email: str = ADA, address: str = HERE) -> None:
    for _ in range(times):
        with pytest.raises(InvalidCredentials):
            await limited_login(email, "wrong password here", address)


async def test_after_too_many_wrong_passwords_even_the_right_one_is_refused_without_being_checked(
    limited_login: LimitedLogin, hasher: FakePasswordHasher
):
    await fail_login(limited_login, LIMIT.max_attempts)
    checked = hasher.verifications

    with pytest.raises(TooManyAttempts) as refused:
        await limited_login(ADA, PASSWORD, HERE)

    assert refused.value.retry_after == LIMIT.lockout
    assert hasher.verifications == checked  # the answer does not depend on the password


async def test_the_lock_of_an_email_holds_for_any_address_and_ends_with_the_lockout(
    limited_login: LimitedLogin, clock: Clock
):
    await fail_login(limited_login, LIMIT.max_attempts)

    with pytest.raises(TooManyAttempts):
        await limited_login(ADA, PASSWORD, ELSEWHERE)
    clock.pass_time(LIMIT.lockout)
    result = await limited_login(ADA, PASSWORD, ELSEWHERE)

    assert isinstance(result, TokenPair)


async def test_an_email_that_does_not_exist_is_locked_the_same_way(limited_login: LimitedLogin):
    await fail_login(limited_login, LIMIT.max_attempts, email="nobody@example.com")

    with pytest.raises(TooManyAttempts):
        await limited_login("nobody@example.com", PASSWORD, HERE)


async def test_failures_below_the_limit_are_forgotten_after_the_window_and_after_a_good_login(
    limited_login: LimitedLogin, clock: Clock
):
    await fail_login(limited_login, LIMIT.max_attempts - 1)
    clock.pass_time(LIMIT.window)
    await fail_login(limited_login, LIMIT.max_attempts - 1)  # the window began again: not locked
    await limited_login(ADA, PASSWORD, HERE)  # a good login clears the count
    await fail_login(limited_login, LIMIT.max_attempts - 1)


async def test_one_address_that_fails_for_many_emails_is_locked_and_another_address_is_not(
    limited_login: LimitedLogin, register_account: RegisterAccount
):
    for number in range(5):
        await fail_login(limited_login, 1, email=f"nobody{number}@example.com")

    with pytest.raises(TooManyAttempts):
        await limited_login(ADA, PASSWORD, HERE)
    await limited_login(ADA, PASSWORD, ELSEWHERE)


async def test_sign_ups_from_one_address_are_limited(
    database: InMemoryDatabase, hasher: FakePasswordHasher, limiter: AttemptLimiter, clock: Clock
):
    register = RegisterAccount(lambda: InMemoryUnitOfWork(database), hasher, clock)
    limited = LimitedRegisterAccount(register, limiter, LIMIT)
    for number in range(LIMIT.max_attempts):
        await limited(f"user{number}@example.com", PASSWORD, HERE)

    with pytest.raises(TooManyAttempts):
        await limited("one-more@example.com", PASSWORD, HERE)
    await limited("one-more@example.com", PASSWORD, ELSEWHERE)


async def test_refreshing_with_tokens_that_do_not_work_is_limited_by_address_and_a_good_token_is_not_counted(
    database: InMemoryDatabase, limiter: AttemptLimiter, clock: Clock, login: Login
):
    session = await login(ADA, PASSWORD)
    refresh = RefreshAccessToken(
        lambda: InMemoryUnitOfWork(database), FakeAccessTokens(), clock, REFRESH_LIFETIME, REFRESH_GRACE
    )
    limited = LimitedRefresh(refresh, limiter, LIMIT)
    for _ in range(LIMIT.max_attempts):
        with pytest.raises(InvalidRefreshToken):
            await limited("a-secret-nobody-was-given", HERE)

    with pytest.raises(TooManyAttempts):
        await limited(session.refresh_token, HERE)
    await limited(session.refresh_token, ELSEWHERE)


async def test_the_counters_whose_window_and_lock_are_over_are_deleted_and_the_others_are_kept(
    database: InMemoryDatabase, limiter: AttemptLimiter, clock: Clock
):
    clean = CleanAttemptCounters(lambda: InMemoryUnitOfWork(database), clock, LIMIT.window)
    await limiter.record("old-failure", LIMIT)
    for _ in range(LIMIT.max_attempts):
        await limiter.record("locked", LIMIT)
    clock.pass_time(LIMIT.window + timedelta(minutes=1))  # the window of both is over, the lock of "locked" is not
    await limiter.record("recent", LIMIT)

    deleted = await clean()

    assert deleted == 1
    assert set(database.attempts) == {"locked", "recent"}
    clock.pass_time(LIMIT.lockout)
    assert await clean() == 2  # "locked" is over now, "recent" had its window over as well


@pytest.fixture
async def ada_id(database: InMemoryDatabase):
    return next(iter(database.accounts))


async def test_wrong_current_passwords_lock_the_account_for_both_changes_and_the_right_one_is_then_refused(
    database: InMemoryDatabase, hasher: FakePasswordHasher, limiter: AttemptLimiter, clock: Clock, ada_id
):
    def unit_of_work() -> InMemoryUnitOfWork:
        return InMemoryUnitOfWork(database)

    password = LimitedChangePassword(ChangePassword(unit_of_work, hasher, clock), limiter, LIMIT)
    email = LimitedChangeEmail(ChangeEmail(unit_of_work, hasher, clock), limiter, LIMIT)
    for _ in range(LIMIT.max_attempts - 1):
        with pytest.raises(InvalidCredentials):
            await password(ada_id, "not the password", "a brand new password")
    with pytest.raises(InvalidCredentials):
        await email(ada_id, "not the password", "new@example.com")  # the same budget of guesses

    checked = hasher.verifications
    with pytest.raises(TooManyAttempts):
        await password(ada_id, PASSWORD, "a brand new password")
    with pytest.raises(TooManyAttempts):
        await email(ada_id, PASSWORD, "new@example.com")
    assert hasher.verifications == checked  # the answer does not depend on the password
    clock.pass_time(LIMIT.lockout)
    await password(ada_id, PASSWORD, "a brand new password")


async def test_a_right_password_clears_the_count_of_wrong_ones(
    database: InMemoryDatabase, hasher: FakePasswordHasher, limiter: AttemptLimiter, clock: Clock, ada_id
):
    change = ChangePassword(lambda: InMemoryUnitOfWork(database), hasher, clock)
    password = LimitedChangePassword(change, limiter, LIMIT)
    for _ in range(LIMIT.max_attempts - 1):
        with pytest.raises(InvalidCredentials):
            await password(ada_id, "not the password", "a brand new password")
    await password(ada_id, PASSWORD, "a brand new password")

    for _ in range(LIMIT.max_attempts - 1):  # the count began again: not locked
        with pytest.raises(InvalidCredentials):
            await password(ada_id, "not the password", "another new password")


@pytest.fixture
def limited_reset(database: InMemoryDatabase, limiter: AttemptLimiter, clock: Clock) -> LimitedPasswordReset:
    request = RequestPasswordReset(lambda: InMemoryUnitOfWork(database), clock, timedelta(minutes=30), "http://x/reset")
    email_limit = Limit(2, LIMIT.window, LIMIT.lockout)
    return LimitedPasswordReset(request, limiter, address_limit=LIMIT, email_limit=email_limit)


async def test_asking_for_links_from_one_address_too_often_is_refused_and_another_address_is_not(
    limited_reset: LimitedPasswordReset,
):
    for _ in range(LIMIT.max_attempts):
        await limited_reset.admit(HERE)

    with pytest.raises(TooManyAttempts):
        await limited_reset.admit(HERE)
    await limited_reset.admit(ELSEWHERE)


async def test_one_email_gets_only_a_few_links_and_the_answer_does_not_tell_it_is_over(
    limited_reset: LimitedPasswordReset, database: InMemoryDatabase
):
    for _ in range(5):
        await limited_reset(ADA)  # nothing is raised, for the emails that exist and for those that do not

    assert len(database.password_reset_tokens) == 2
    await limited_reset("nobody@example.com")
