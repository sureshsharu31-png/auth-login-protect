"""Protected routes.

The profile route verifies its Bearer token in Stage 3. The dashboard route
is protected by the reusable dependencies added in Stage 4.
"""

from fastapi import APIRouter, Depends

from app.dependencies import AuthenticatedSession, get_current_session
from app.schemas import UserOut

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
def profile(
    session: AuthenticatedSession = Depends(get_current_session),
) -> UserOut:
    return session.user


@router.get(
    "/dashboard",
    summary="Read the current user dashboard",
    description="Returns a welcome message for the authenticated user.",
)
def dashboard() -> dict[str, str]:
    return {"message": "Dashboard route placeholder."}
