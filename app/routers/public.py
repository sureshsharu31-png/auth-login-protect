"""Routes that do not require authentication."""

from fastapi import APIRouter

from app.schemas import PublicInfoResponse

router = APIRouter(prefix="/public", tags=["Public"])


@router.get(
    "/info",
    response_model=PublicInfoResponse,
    summary="Read public information",
    description="This endpoint is open to everyone and does not need a token.",
)
def public_info() -> PublicInfoResponse:
    return PublicInfoResponse(message="Welcome stranger! This info is public.")
