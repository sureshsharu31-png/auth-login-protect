"""FastAPI application entry point for Auth Login & Protect."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import APP_NAME, APP_VERSION, get_settings
from app.error_handlers import register_exception_handlers
from app.routers import auth, protected, public, triage

API_DESCRIPTION = """
Authentication and route protection API backed by **Supabase Auth**.

## Quick start

1. Call `POST /auth/signup` to create an account.
2. Call `POST /auth/login` and copy the `access_token`.
3. Click **Authorize** and paste the token into the **BearerAuth** field.
   Paste only the token; Swagger UI adds the `Bearer ` prefix.
4. Call `GET /protected/profile`, `GET /protected/dashboard`, or
   `POST /auth/logout`.

All tokens are verified by Supabase Auth. The API never decodes JWT claims
locally. Errors always use the shape `{"error": "..."}`.
""".strip()

OPENAPI_TAGS = [
    {"name": "System", "description": "Root and health check endpoints."},
    {
        "name": "Authentication",
        "description": "Signup, login, and session logout.",
    },
    {"name": "Public", "description": "Endpoints that need no token."},
    {"name": "Protected",
        "description": "Endpoints that need `Authorization: Bearer <access_token>`.",
    },
    {
        "name": "Triage",
        "description": "Support-message triage. Needs no token.",
    },
]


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
        description=API_DESCRIPTION,
        openapi_tags=OPENAPI_TAGS,
        docs_url="/docs",
        redoc_url="/redoc",
        swagger_ui_parameters={
            "persistAuthorization": True,
            "displayRequestDuration": True,
        },
        lifespan=lifespan,
    )
    register_exception_handlers(application)
    application.include_router(auth.router)
    application.include_router(public.router)
    application.include_router(protected.router)
    application.include_router(triage.router)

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
