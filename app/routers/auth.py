"""Authentication routes: signup, login, and logout."""

from fastapi import APIRouter, Depends, Response, status

from app.dependencies import (
    AuthenticatedSession,
    get_auth_service,
    get_current_session,
)
from app.schemas import (
    ErrorResponse,
    LoginRequest,
    LoginResponse,
    SignupRequest,
    SignupResponse,
    ValidationErrorResponse,
)
from app.services.supabase_auth import SupabaseAuthService

router = APIRouter(prefix="/auth", tags=["Authentication"])

_VALIDATION_RESPONSE = {
    "model": ValidationErrorResponse,
    "description": "Request body is invalid.",
}
_RATE_LIMIT_RESPONSE = {
    "model": ErrorResponse,
    "description": "Too many requests. Try again later.",
}
_UNAVAILABLE_RESPONSE = {
    "model": ErrorResponse,
    "description": "Supabase Auth is temporarily unavailable.",
}


@router.post(
    "/signup",
    status_code=status.HTTP_201_CREATED,
    response_model=SignupResponse,
    summary="Create a new account",
    description=(
        "Create a Supabase Auth user with email and password. When email "
        "confirmation is disabled, the response includes a session. When it "
        "is enabled, `session` is null until the user confirms the email."
    ),
    responses={
        400: {
            "model": ErrorResponse,
            "description": "Supabase rejected the signup request.",
        },
        409: {
            "model": ErrorResponse,
            "description": "An account with this email already exists.",
        },
        422: _VALIDATION_RESPONSE,
        429: _RATE_LIMIT_RESPONSE,
        503: _UNAVAILABLE_RESPONSE,
    },
)
def signup(
    payload: SignupRequest,
    auth: SupabaseAuthService = Depends(get_auth_service),
) -> SignupResponse:
    result = auth.signup(
        email=str(payload.email),
        password=payload.password.get_secret_value(),
        metadata=payload.metadata,
    )

    if result.session is None:
        message = (
            "Signup successful. Check your email to confirm your account, "
            "then log in."
        )
    else:
        message = (
            "Signup successful. Use the access token to call protected endpoints."
        )

    return SignupResponse(message=message, user=result.user, session=result.session)


@router.post(
    "/login",
    status_code=status.HTTP_200_OK,
    response_model=LoginResponse,
    summary="Log in and get tokens",
    description=(
        "Authenticate with email and password. Send the returned "
        "`access_token` as `Authorization: Bearer <token>`."
    ),
    responses={
        401: {
            "model": ErrorResponse,
            "description": "Invalid email or password.",
        },
        403: {
            "model": ErrorResponse,
            "description": "Email address has not been confirmed.",
        },
        422: _VALIDATION_RESPONSE,
        429: _RATE_LIMIT_RESPONSE,
        503: _UNAVAILABLE_RESPONSE,
    },
)
def login(
    payload: LoginRequest,
    auth: SupabaseAuthService = Depends(get_auth_service),
) -> LoginResponse:
    result = auth.login(
        email=str(payload.email),
        password=payload.password.get_secret_value(),
    )
    return LoginResponse(
        access_token=result.session.access_token,
        refresh_token=result.session.refresh_token,
        token_type=result.session.token_type,
        expires_in=result.session.expires_in,
        expires_at=result.session.expires_at,
        user=result.user,
    )


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    response_model=None,
    summary="Log out and revoke the current session",
    description=(
        "Verify the Bearer access token, then revoke the Supabase session. "
        "Returns 204 No Content on success."
    ),
    responses={
        401: {
            "model": ErrorResponse,
            "description": "Access token is missing, invalid, or expired.",
        },
        429: _RATE_LIMIT_RESPONSE,
        503: _UNAVAILABLE_RESPONSE,
    },
)
def logout(
    session: AuthenticatedSession = Depends(get_current_session),
    auth: SupabaseAuthService = Depends(get_auth_service),
) -> Response:
    auth.logout(session.access_token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
