"""Protected routes.

Stage 2 adds the route shells. Token verification is wired in later stages.
"""

from fastapi import APIRouter

router = APIRouter(prefix="/protected", tags=["Protected"])


@router.get(
    "/profile",
    summary="Read the current user profile",
    description="Returns the authenticated user's profile.",
)
def profile() -> dict[str, str]:
    return {"message": "Profile route placeholder."}


@router.get(
    "/dashboard",
    summary="Read the current user dashboard",
    description="Returns a welcome message for the authenticated user.",
)
def dashboard() -> dict[str, str]:
    return {"message": "Dashboard route placeholder."}
