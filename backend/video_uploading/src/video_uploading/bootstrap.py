import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, datetime

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from mytube_common.auth import JwksClient, JwtVerifier
from mytube_common.http import create_current_account, database_is_up
from mytube_common.observability import setup_observability
from mytube_common.process import run_every
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from video_uploading.adapters.inbound.http.errors import register_error_handlers
from video_uploading.adapters.inbound.http.health import router as health_router
from video_uploading.adapters.inbound.http.ready import create_ready_router
from video_uploading.adapters.inbound.http.uploads import create_uploads_router
from video_uploading.adapters.outbound.postgres.unit_of_work import PostgresUnitOfWork
from video_uploading.adapters.outbound.s3.storage import S3ObjectStorage
from video_uploading.application.cancel_upload import CancelUpload
from video_uploading.application.clean_abandoned_uploads import CleanAbandonedUploads
from video_uploading.application.complete_upload import CompleteUpload
from video_uploading.application.get_upload import GetUpload
from video_uploading.application.limits import UploadLimits
from video_uploading.application.retry_processing import RetryProcessing
from video_uploading.application.sign_parts import SignParts
from video_uploading.application.start_upload import StartUpload
from video_uploading.settings import Settings

DATABASE_CONNECT_TIMEOUT = 3  # seconds; a readiness check must not hang on a database that is down
JWKS_TIMEOUT = 3  # seconds; a request must not wait long for the keys of auth


def create_app(settings: Settings | None = None, jwks_http: httpx.AsyncClient | None = None) -> FastAPI:
    """`jwks_http` is the HTTP client that fetches the keys of auth; the tests give one with a fake auth behind it."""
    settings = settings or Settings()

    # Adapters and use cases (the only place that knows both)
    engine = create_async_engine(settings.database_url, connect_args={"connect_timeout": DATABASE_CONNECT_TIMEOUT})
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    def unit_of_work() -> PostgresUnitOfWork:
        return PostgresUnitOfWork(sessions, settings.storage_bucket)

    storage = S3ObjectStorage(
        settings.storage_endpoint,
        settings.storage_public_endpoint or settings.storage_endpoint,
        settings.storage_access_key,
        settings.storage_secret_key.get_secret_value(),
        settings.storage_bucket,
    )
    limits = UploadLimits(
        max_size=settings.max_upload_size,
        preferred_part_size=settings.part_size,
        content_types=frozenset(settings.content_types),
        max_parts_per_request=settings.max_parts_per_request,
        part_url_lifetime=settings.part_url_lifetime,
        max_open_uploads=settings.max_open_uploads,
        max_uploads_per_day=settings.max_uploads_per_day,
        max_retry_requests=settings.max_retry_requests,
        retry_window=settings.retry_window,
        open_upload_age=settings.open_upload_age,
    )
    http = jwks_http or httpx.AsyncClient(timeout=JWKS_TIMEOUT)
    verifier = JwtVerifier(JwksClient(settings.jwks_url, http), settings.jwt_issuer, settings.jwt_audience)

    clean_abandoned_uploads = CleanAbandonedUploads(unit_of_work, _now, settings.abandoned_upload_age)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
        cleaning = asyncio.create_task(run_every(settings.cleanup_interval.total_seconds(), clean_abandoned_uploads))
        yield
        cleaning.cancel()
        await http.aclose()
        await engine.dispose()

    app = FastAPI(lifespan=lifespan)
    setup_observability(app)
    register_error_handlers(app)

    # Routers
    app.include_router(health_router)
    app.include_router(create_ready_router(lambda: database_is_up(engine)))
    app.include_router(
        create_uploads_router(
            create_current_account(verifier),
            StartUpload(unit_of_work, storage, _now, limits),
            SignParts(unit_of_work, storage, _now, limits),
            GetUpload(unit_of_work, storage),
            CompleteUpload(unit_of_work, storage),
            RetryProcessing(unit_of_work, limits, _now),
            CancelUpload(unit_of_work, storage),
        )
    )

    # Middlewares
    # the browser calls this service with an Authorization header, so it needs the preflight for POST and the header
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "Authorization"],
    )

    return app


def _now() -> datetime:
    return datetime.now(UTC)
