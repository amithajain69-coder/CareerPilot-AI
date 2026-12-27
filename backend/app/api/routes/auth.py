import secrets
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import get_current_user
from app.core.config import Settings, get_settings
from app.core.database import get_session
from app.core.rate_limit import InMemoryRateLimiter
from app.core.security import create_csrf_token
from app.models import User
from app.schemas.auth import (
    AuthenticatedUser,
    AuthResponse,
    LoginRequest,
    RegisterRequest,
)
from app.services.auth import (
    AccountAlreadyExistsError,
    AuthService,
    AuthTokens,
    InvalidCredentialsError,
    InvalidRefreshTokenError,
)

router = APIRouter(prefix="/auth", tags=["auth"])
rate_limiter = InMemoryRateLimiter()
REFRESH_COOKIE_NAME = "__Host-refresh_token"
CSRF_COOKIE_NAME = "__Host-csrf_token"
CSRF_HEADER_NAME = "X-CSRF-Token"


@router.get("/csrf", status_code=204)
async def issue_csrf_cookie(response: Response) -> Response:
    _set_csrf_cookie(response, create_csrf_token())
    response.status_code = 204
    return response


async def limit_registration(request: Request) -> None:
    await rate_limiter.enforce(
        request,
        action="register",
        limit=5,
        window_seconds=60 * 60,
    )


def _set_csrf_cookie(response: Response, csrf_token: str) -> None:
    response.headers["Cache-Control"] = "no-store"
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        max_age=60 * 60,
        httponly=False,
        secure=True,
        samesite="strict",
        path="/",
    )


async def limit_login(request: Request) -> None:
    await rate_limiter.enforce(
        request,
        action="login",
        limit=10,
        window_seconds=60,
    )


def _set_auth_cookies(
    response: Response, tokens: AuthTokens, settings: Settings
) -> None:
    max_age = settings.refresh_token_ttl_days * 24 * 60 * 60
    response.headers["Cache-Control"] = "no-store"
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=tokens.refresh_token,
        max_age=max_age,
        httponly=True,
        secure=True,
        samesite="strict",
        path="/",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=tokens.csrf_token,
        max_age=max_age,
        httponly=False,
        secure=True,
        samesite="strict",
        path="/",
    )


def _clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        path="/",
        secure=True,
        httponly=True,
        samesite="strict",
    )
    response.delete_cookie(
        key=CSRF_COOKIE_NAME,
        path="/",
        secure=True,
        httponly=False,
        samesite="strict",
    )


def _require_csrf(request: Request, csrf_header: str | None) -> None:
    csrf_cookie = request.cookies.get(CSRF_COOKIE_NAME)
    if (
        csrf_cookie is None
        or csrf_header is None
        or not secrets.compare_digest(csrf_cookie, csrf_header)
    ):
        raise HTTPException(status_code=403)


def _auth_response(tokens: AuthTokens) -> AuthResponse:
    return AuthResponse(
        access_token=tokens.access_token,
        expires_in=tokens.expires_in,
        user=AuthenticatedUser(id=tokens.user_id, email=tokens.email),
    )


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=201,
    dependencies=[Depends(limit_registration)],
)
async def register(
    request: Request,
    payload: RegisterRequest,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    csrf_header: Annotated[str | None, Header(alias=CSRF_HEADER_NAME)] = None,
) -> AuthResponse:
    _require_csrf(request, csrf_header)
    service = AuthService(session, settings)
    try:
        tokens = await service.register(
            str(payload.email),
            payload.password.get_secret_value(),
        )
    except AccountAlreadyExistsError:
        raise HTTPException(status_code=409) from None

    _set_auth_cookies(response, tokens, settings)
    return _auth_response(tokens)


@router.post(
    "/login",
    response_model=AuthResponse,
    dependencies=[Depends(limit_login)],
)
async def login(
    request: Request,
    payload: LoginRequest,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    csrf_header: Annotated[str | None, Header(alias=CSRF_HEADER_NAME)] = None,
) -> AuthResponse:
    _require_csrf(request, csrf_header)
    service = AuthService(session, settings)
    try:
        tokens = await service.login(
            str(payload.email),
            payload.password.get_secret_value(),
        )
    except InvalidCredentialsError:
        raise HTTPException(status_code=401) from None

    _set_auth_cookies(response, tokens, settings)
    return _auth_response(tokens)


@router.post("/refresh", response_model=AuthResponse)
async def refresh(
    request: Request,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    csrf_header: Annotated[str | None, Header(alias=CSRF_HEADER_NAME)] = None,
) -> AuthResponse:
    _require_csrf(request, csrf_header)
    refresh_token = request.cookies.get(REFRESH_COOKIE_NAME)
    if refresh_token is None:
        raise HTTPException(status_code=401)

    try:
        tokens = await AuthService(session, settings).refresh(refresh_token)
    except InvalidRefreshTokenError:
        raise HTTPException(status_code=401) from None

    _set_auth_cookies(response, tokens, settings)
    return _auth_response(tokens)


@router.post("/logout", status_code=204)
async def logout(
    request: Request,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    csrf_header: Annotated[str | None, Header(alias=CSRF_HEADER_NAME)] = None,
) -> Response:
    _require_csrf(request, csrf_header)
    await AuthService(session, settings).logout(
        request.cookies.get(REFRESH_COOKIE_NAME)
    )
    _clear_auth_cookies(response)
    response.status_code = 204
    return response


@router.get("/me", response_model=AuthenticatedUser)
async def me(
    user: Annotated[User, Depends(get_current_user)],
) -> AuthenticatedUser:
    return AuthenticatedUser(id=user.id, email=user.email)
