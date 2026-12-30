"""Protected routes that need a verified Supabase user."""

from fastapi import APIRouter, Depends

from app.dependencies import get_current_user
from app.schemas import DashboardResponse, UserOut

router = APIRouter(prefix="/protected", tags=["Protected"])


@router.get(
    "/profile",
    response_model=UserOut,
    summary="Read the current user profile",
    description=(
        "Verify the Bearer access token with Supabase Auth and return the "
        "matching user profile."
    ),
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
)
def dashboard(
    current_user: UserOut = Depends(get_current_user),
) -> DashboardResponse:
    name = current_user.email or "user"
    return DashboardResponse(
        message=f"Welcome to your personal dashboard, {name}!",
        status="authenticated",
    )
