"""Protected routes that need a verified Supabase user."""

from fastapi import APIRouter, Depends

from app.dependencies import get_current_user
from app.schemas import (
    DashboardResponse,
    ErrorResponse,
    UserOut,
    ValidationErrorResponse,
)

router = APIRouter(prefix="/protected", tags=["Protected"])

_PROTECTED_RESPONSES = {
    401: {
        "model": ErrorResponse,
        "description": "Access token is missing, invalid, or expired.",
    },
    422: {
        "model": ValidationErrorResponse,
        "description": "Request parameters are invalid.",
    },
    429: {
        "model": ErrorResponse,
        "description": "Too many requests. Try again later.",
    },
    503: {
        "model": ErrorResponse,
        "description": "Supabase Auth is temporarily unavailable.",
    },
}


@router.get(
    "/profile",
    response_model=UserOut,
    summary="Read the current user profile",
    description=(
        "Verify the Bearer access token with Supabase Auth and return the "
        "matching user profile."
    ),
    responses=_PROTECTED_RESPONSES,
)
def profile(current_user: UserOut = Depends(get_current_user)) -> UserOut:
    return current_user


@router.get(
    "/dashboard",
    response_model=DashboardResponse,
    summary="Read the current user dashboard",
    description=(
        "Verify the Bearer access token and return a personalized dashboard "
        "welcome message."
    ),
    responses=_PROTECTED_RESPONSES,
)
def dashboard(
    current_user: UserOut = Depends(get_current_user),
) -> DashboardResponse:
    name = current_user.email or "user"
    return DashboardResponse(
        message=f"Welcome to your personal dashboard, {name}!",
        status="authenticated",
    )
