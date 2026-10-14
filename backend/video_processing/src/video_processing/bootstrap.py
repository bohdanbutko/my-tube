from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from video_processing.adapters.inbound.http.health import router as health_router
from video_processing.settings import Settings


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    app = FastAPI()

    # Routers
    app.include_router(health_router)

    # Middlewares
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins)

    return app
