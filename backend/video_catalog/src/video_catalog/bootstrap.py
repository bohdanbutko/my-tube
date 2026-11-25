from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from mytube_common.auth import JwksClient, JwtVerifier
from mytube_common.observability import setup_observability
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from video_catalog.application.commands.change_video_details import ChangeVideoDetailsHandler
from video_catalog.application.queries.get_feed import GetFeedHandler
from video_catalog.application.queries.get_my_videos import GetMyVideosHandler
from video_catalog.application.queries.get_video_page import GetVideoPageHandler
from video_catalog.infrastructure.postgres.feed import PostgresFeedReadModel
from video_catalog.infrastructure.postgres.my_videos import PostgresMyVideosReadModel
from video_catalog.infrastructure.postgres.readiness import database_is_up
from video_catalog.infrastructure.postgres.unit_of_work import PostgresUnitOfWork
from video_catalog.infrastructure.postgres.video_page import PostgresVideoPageReadModel
from video_catalog.presentation.http.authentication import create_current_account
from video_catalog.presentation.http.feed import create_feed_router
from video_catalog.presentation.http.health import router as health_router
from video_catalog.presentation.http.my_videos import create_my_videos_router
from video_catalog.presentation.http.ready import create_ready_router
from video_catalog.presentation.http.video_details import create_video_details_router
from video_catalog.presentation.http.video_page import create_video_page_router
from video_catalog.settings import Settings

JWKS_TIMEOUT = 3  # seconds; a request must not wait long for the keys of auth
DATABASE_CONNECT_TIMEOUT = 3  # seconds; a readiness check must not hang on a database that is down


def create_app(settings: Settings | None = None, jwks_http: httpx.AsyncClient | None = None) -> FastAPI:
    """`jwks_http` is the HTTP client that fetches the keys of auth; the tests give one with a fake auth behind it."""
    settings = settings or Settings()

    engine = create_async_engine(settings.database_url, connect_args={"connect_timeout": DATABASE_CONNECT_TIMEOUT})
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    http = jwks_http or httpx.AsyncClient(timeout=JWKS_TIMEOUT)
    verifier = JwtVerifier(JwksClient(settings.jwks_url, http), settings.jwt_issuer)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
        yield
        await http.aclose()
        await engine.dispose()

    app = FastAPI(lifespan=lifespan)
    setup_observability(app)
    app.include_router(health_router)
    app.include_router(create_ready_router(lambda: database_is_up(engine)))
    app.include_router(create_feed_router(GetFeedHandler(PostgresFeedReadModel(sessions))))
    app.include_router(
        create_my_videos_router(
            create_current_account(verifier), GetMyVideosHandler(PostgresMyVideosReadModel(sessions))
        )
    )
    app.include_router(create_video_page_router(GetVideoPageHandler(PostgresVideoPageReadModel(sessions))))
    app.include_router(
        create_video_details_router(
            create_current_account(verifier), ChangeVideoDetailsHandler(lambda: PostgresUnitOfWork(sessions))
        )
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "PUT"],  # the default is GET only, and the preflight of a PUT would fail
        allow_headers=["Authorization", "Content-Type"],
    )

    return app
