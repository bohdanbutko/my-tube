from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from mytube_common.observability import setup_observability

from auth.adapters.inbound.http.health import router as health_router
from auth.settings import Settings


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    app = FastAPI()
    setup_observability(app)

    # Routers
    app.include_router(health_router)

    # Middlewares
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins)

    return app
