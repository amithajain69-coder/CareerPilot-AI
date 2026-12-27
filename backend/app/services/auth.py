import asyncio
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.security import (
    create_access_token,
    create_csrf_token,
    create_refresh_token,
    dummy_password_hash,
    hash_password,
    hash_refresh_token,
    password_hasher,
    verify_password,
)
from app.models import RefreshToken, User
from app.repositories.auth import AuthRepository


class AccountAlreadyExistsError(Exception):
    pass


class InvalidCredentialsError(Exception):
    pass


class InvalidRefreshTokenError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class AuthTokens:
    user_id: uuid.UUID
    email: str
    access_token: str
    refresh_token: str
    csrf_token: str
    expires_in: int


class AuthService:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self._session = session
        self._settings = settings
        self._repository = AuthRepository(session)

    async def register(self, email: str, password: str) -> AuthTokens:
        normalized_email = email.strip().casefold()
        try:
            async with self._session.begin():
                if await self._repository.get_user_by_email(normalized_email):
                    raise AccountAlreadyExistsError

                password_hash = await asyncio.to_thread(hash_password, password)
                user = User(email=normalized_email, password_hash=password_hash)
                self._session.add(user)
                await self._session.flush()
                return self._issue_tokens(user)
        except IntegrityError as error:
            raise AccountAlreadyExistsError from error

    async def login(self, email: str, password: str) -> AuthTokens:
        normalized_email = email.strip().casefold()
        async with self._session.begin():
            user = await self._repository.get_user_by_email(normalized_email)
            candidate_hash = (
                user.password_hash
                if user and user.password_hash
                else dummy_password_hash
            )
            valid_password = await asyncio.to_thread(
                verify_password,
                password,
                candidate_hash,
            )
            if user is None or user.password_hash is None or not valid_password:
                raise InvalidCredentialsError
            if password_hasher.check_needs_rehash(user.password_hash):
                user.password_hash = await asyncio.to_thread(hash_password, password)
            return self._issue_tokens(user)

    async def refresh(self, refresh_token: str) -> AuthTokens:
        token_hash = hash_refresh_token(refresh_token)
        now = datetime.now(UTC)
        async with self._session.begin():
            record = await self._repository.get_refresh_token_for_update(token_hash)
            if record is None or record.revoked_at is not None:
                raise InvalidRefreshTokenError

            expires_at = record.expires_at
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=UTC)
            if expires_at <= now:
                raise InvalidRefreshTokenError

            user = await self._repository.get_user_by_id(record.user_id)
            if user is None:
                raise InvalidRefreshTokenError

            record.revoked_at = now
            return self._issue_tokens(user)

    async def logout(self, refresh_token: str | None) -> None:
        if refresh_token is None:
            return
        async with self._session.begin():
            record = await self._repository.get_refresh_token_for_update(
                hash_refresh_token(refresh_token)
            )
            if record is not None and record.revoked_at is None:
                record.revoked_at = datetime.now(UTC)

    def _issue_tokens(self, user: User) -> AuthTokens:
        access_token = create_access_token(user.id, self._settings)
        refresh_token = create_refresh_token()
        now = datetime.now(UTC)
        expires_at = now + timedelta(days=self._settings.refresh_token_ttl_days)
        self._session.add(
            RefreshToken(
                user_id=user.id,
                token_hash=hash_refresh_token(refresh_token),
                expires_at=expires_at,
            )
        )
        return AuthTokens(
            user_id=user.id,
            email=user.email,
            access_token=access_token,
            refresh_token=refresh_token,
            csrf_token=create_csrf_token(),
            expires_in=self._settings.access_token_ttl_minutes * 60,
        )
