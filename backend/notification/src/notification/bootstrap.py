import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from mytube_common.auth import JwksClient, JwtVerifier
from mytube_common.http import create_current_account, database_is_up
from mytube_common.observability import setup_observability
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from notification.adapters.inbound.http.health import router as health_router
from notification.adapters.inbound.http.ready import create_ready_router
from notification.adapters.inbound.http.stream import create_stream_router
from notification.adapters.outbound.postgres.inbox_reader import PostgresInboxReader
from notification.adapters.outbound.postgres.listener import ring_on_new_entries
from notification.application.wake import Wake
from notification.settings import Settings

JWKS_TIMEOUT = 3  # seconds; a request must not wait long for the keys of auth
DATABASE_CONNECT_TIMEOUT = 3  # seconds; a readiness check must not hang on a database that is down


def create_app(settings: Settings | None = None, jwks_http: httpx.AsyncClient | None = None) -> FastAPI:
    """`jwks_http` is the HTTP client that fetches the keys of auth; the tests give one with a fake auth behind it."""
    settings = settings or Settings()
    engine = create_async_engine(settings.database_url, connect_args={"connect_timeout": DATABASE_CONNECT_TIMEOUT})
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    http = jwks_http or httpx.AsyncClient(timeout=JWKS_TIMEOUT)
    verifier = JwtVerifier(JwksClient(settings.jwks_url, http), settings.jwt_issuer, settings.jwt_audience)

    wake = Wake()

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
        listening = asyncio.create_task(ring_on_new_entries(settings.database_url, wake))
        yield
        listening.cancel()
        await http.aclose()
        await engine.dispose()

    app = FastAPI(lifespan=lifespan)
    setup_observability(app)

    # Routers
    app.include_router(health_router)
    app.include_router(create_ready_router(lambda: database_is_up(engine)))
    app.include_router(
        create_stream_router(
            create_current_account(verifier),
            PostgresInboxReader(sessions),
            wake,
            settings.stream_wait_seconds,
            settings.stream_max_seconds,
            settings.max_streams_per_account,
        )
    )

    # Middlewares: the page is on another origin and asks with the token and, on a reconnect, the id of the last event.
    app.add_middleware(
        CORSMiddleware, allow_origins=settings.cors_origins, allow_headers=["Authorization", "Last-Event-ID"]
    )

    return app
