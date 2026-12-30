"""FastAPI application entry point for Auth Login & Protect."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import APP_NAME, APP_VERSION, get_settings
from app.error_handlers import register_exception_handlers
from app.routers import auth, protected, public


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Fail fast when required configuration is missing."""

    get_settings()
    yield


def create_app() -> FastAPI:
    """Application factory."""

    application = FastAPI(
        title=APP_NAME,
        version=APP_VERSION,
        lifespan=lifespan,
    )
    register_exception_handlers(application)
    application.include_router(auth.router)
    application.include_router(public.router)
    application.include_router(protected.router)

    @application.get("/", tags=["System"], summary="API root")
    def root() -> dict[str, str]:
        return {
            "name": APP_NAME,
            "version": APP_VERSION,
            "docs": "/docs",
            "health": "/health",
        }

    @application.get("/health", tags=["System"], summary="Health check")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return application


app = create_app()
