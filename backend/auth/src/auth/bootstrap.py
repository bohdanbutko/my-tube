import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager, suppress
from datetime import UTC, datetime

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from mytube_common.http import database_is_up, register_validation_error_handler
from mytube_common.observability import setup_observability
from mytube_common.process import run_every
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from auth.adapters.inbound.http.account import create_account_router
from auth.adapters.inbound.http.accounts import create_accounts_router
from auth.adapters.inbound.http.health import router as health_router
from auth.adapters.inbound.http.jwks import create_jwks_router
from auth.adapters.inbound.http.limits import register_too_many_attempts_handler
from auth.adapters.inbound.http.login import create_login_router
from auth.adapters.inbound.http.password_reset import create_password_reset_router
from auth.adapters.inbound.http.ready import create_ready_router
from auth.adapters.inbound.http.service import create_service_router
from auth.adapters.inbound.http.session import create_session_router
from auth.adapters.outbound.argon2_hasher import Argon2PasswordHasher
from auth.adapters.outbound.configured_service_clients import ConfiguredServiceClients
from auth.adapters.outbound.jwt_access_tokens import JwtAccessTokens
from auth.adapters.outbound.postgres.unit_of_work import PostgresUnitOfWork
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
from auth.application.clean_expired_tokens import CleanExpiredTokens
from auth.application.login import Login
from auth.application.logout import Logout
from auth.application.ports import Limit
from auth.application.refresh_access_token import RefreshAccessToken
from auth.application.register_account import RegisterAccount
from auth.application.request_password_reset import RequestPasswordReset
from auth.application.reset_password import ResetPassword
from auth.application.service_tokens import IssueServiceToken, LookUpEmail
from auth.settings import Settings

DATABASE_CONNECT_TIMEOUT = 3  # seconds; a readiness check must not hang on a database that is down


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()

    # Adapters and use cases (the only place that knows both)
    engine = create_async_engine(settings.database_url, connect_args={"connect_timeout": DATABASE_CONNECT_TIMEOUT})
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    def unit_of_work() -> PostgresUnitOfWork:
        return PostgresUnitOfWork(sessions)

    hasher = Argon2PasswordHasher()
    access_tokens = JwtAccessTokens(
        settings.jwt_private_key_file.read_text(),
        settings.jwt_issuer,
        settings.jwt_audience,
        settings.access_token_lifetime,
        _now,
    )
    limiter = AttemptLimiter(unit_of_work, _now)

    def limit(max_attempts: int) -> Limit:
        return Limit(max_attempts, settings.attempt_window, settings.attempt_lockout)

    register_account = LimitedRegisterAccount(
        RegisterAccount(unit_of_work, hasher, _now), limiter, limit(settings.signup_max_per_address)
    )
    login = LimitedLogin(
        Login(unit_of_work, hasher, access_tokens, _now, settings.refresh_token_lifetime),
        limiter,
        email_limit=limit(settings.login_max_failures_per_email),
        address_limit=limit(settings.login_max_failures_per_address),
    )
    refresh_access_token = LimitedRefresh(
        RefreshAccessToken(unit_of_work, access_tokens, _now, settings.refresh_token_lifetime, settings.refresh_grace),
        limiter,
        limit(settings.refresh_max_failures_per_address),
    )
    logout = Logout(unit_of_work, _now)
    password_check_limit = limit(settings.password_check_max_failures)
    change_password = LimitedChangePassword(ChangePassword(unit_of_work, hasher, _now), limiter, password_check_limit)
    change_email = LimitedChangeEmail(ChangeEmail(unit_of_work, hasher, _now), limiter, password_check_limit)
    request_password_reset = LimitedPasswordReset(
        RequestPasswordReset(unit_of_work, _now, settings.password_reset_lifetime, settings.password_reset_url),
        limiter,
        address_limit=limit(settings.password_reset_max_per_address),
        email_limit=limit(settings.password_reset_max_per_email),
    )
    reset_password = ResetPassword(unit_of_work, hasher, _now)
    issue_service_token = IssueServiceToken(ConfiguredServiceClients(settings.service_clients), access_tokens)
    look_up_email = LookUpEmail(unit_of_work, access_tokens)

    clean_attempt_counters = CleanAttemptCounters(unit_of_work, _now, settings.attempt_window)
    clean_expired_tokens = CleanExpiredTokens(unit_of_work, _now)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
        cleaning = [
            asyncio.create_task(run_every(settings.attempt_cleanup_interval.total_seconds(), clean_attempt_counters)),
            asyncio.create_task(run_every(settings.token_cleanup_interval.total_seconds(), clean_expired_tokens)),
        ]
        yield
        for task in cleaning:
            task.cancel()
        for task in cleaning:
            with suppress(asyncio.CancelledError):
                await task
        await engine.dispose()

    app = FastAPI(lifespan=lifespan)
    setup_observability(app)
    register_validation_error_handler(app)
    register_too_many_attempts_handler(app)

    # Routers
    app.include_router(health_router)
    app.include_router(create_ready_router(lambda: database_is_up(engine)))
    app.include_router(create_accounts_router(register_account))
    app.include_router(create_jwks_router([access_tokens.public_jwk]))
    app.include_router(create_login_router(login, settings.cookie_secure, settings.refresh_token_lifetime))
    app.include_router(create_account_router(change_password, change_email, access_tokens))
    app.include_router(create_password_reset_router(request_password_reset, reset_password))
    app.include_router(create_service_router(issue_service_token, look_up_email))
    session_router = create_session_router(
        refresh_access_token, logout, settings.cookie_secure, settings.refresh_token_lifetime
    )
    app.include_router(session_router)

    # Middlewares
    # credentials: the refresh cookie travels with the requests of the client; the origins are listed, never '*'
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST"],  # the default is GET only, and a browser's preflight for a POST would fail
        allow_headers=["Content-Type", "Authorization"],
    )

    return app


def _now() -> datetime:
    return datetime.now(UTC)
