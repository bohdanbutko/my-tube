from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, datetime

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from mytube_common.auth import JwksClient, JwtVerifier
from mytube_common.observability import setup_observability
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from user.adapters.inbound.http.authentication import create_current_account
from user.adapters.inbound.http.health import router as health_router
from user.adapters.inbound.http.profiles import create_profiles_router
from user.adapters.inbound.http.ready import create_ready_router
from user.adapters.outbound.postgres.readiness import database_is_up
from user.adapters.outbound.postgres.unit_of_work import PostgresUnitOfWork
from user.application.change_profile import ChangeProfile
from user.application.get_profile import GetProfile
from user.settings import Settings

JWKS_TIMEOUT = 3  # seconds; a request must not wait long for the keys of auth
DATABASE_CONNECT_TIMEOUT = 3  # seconds; a readiness check must not hang on a database that is down
AVATAR_BUCKET = "avatars"


def create_app(settings: Settings | None = None, jwks_http: httpx.AsyncClient | None = None) -> FastAPI:
    """`jwks_http` is the HTTP client that fetches the keys of auth; the tests give one with a fake auth behind it."""
    settings = settings or Settings()
    engine = create_async_engine(settings.database_url, connect_args={"connect_timeout": DATABASE_CONNECT_TIMEOUT})
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    http = jwks_http or httpx.AsyncClient(timeout=JWKS_TIMEOUT)
    verifier = JwtVerifier(JwksClient(settings.jwks_url, http), settings.jwt_issuer)

    def unit_of_work() -> PostgresUnitOfWork:
        return PostgresUnitOfWork(sessions)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
        yield
        await http.aclose()
        await engine.dispose()

    app = FastAPI(lifespan=lifespan)
    setup_observability(app)

    # Routers
    app.include_router(health_router)
    app.include_router(create_ready_router(lambda: database_is_up(engine)))
    app.include_router(
        create_profiles_router(
            create_current_account(verifier), GetProfile(unit_of_work), ChangeProfile(unit_of_work, _now), AVATAR_BUCKET
        )
    )

    # Middlewares
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "PUT", "POST"],  # the default is GET only, and the preflight of the others would fail
        allow_headers=["Authorization", "Content-Type"],
    )

    return app


def _now() -> datetime:
    return datetime.now(UTC)
