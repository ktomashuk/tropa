import hashlib
import secrets
from datetime import datetime

from sqlalchemy import delete, insert, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from tropa.domain.users.entities import User
from tropa.domain.users.value_objects import AuthProvider, DisplayName, ExternalIdentity, UserId
from tropa.infrastructure.orm import AuthIdentityRow, SessionRow, UserRow


class SqlUsers:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_or_create_by_identity(
        self, identity: ExternalIdentity, display_name: DisplayName
    ) -> User:
        row = await self._find(identity)
        if row is None:
            user_id = await self._create(identity, display_name)
            if user_id is not None:
                return User(user_id, display_name)
            # A concurrent first sign-in won the race. Needs READ COMMITTED (Postgres' default):
            # this new statement sees the winner's committed row. Under REPEATABLE READ or
            # SERIALIZABLE the ON CONFLICT above raises a serialization error instead.
            row = await self._find(identity)
            if row is None:
                raise RuntimeError(f"Identity {identity} conflicted but cannot be found")
        if identity.provider is AuthProvider.TELEGRAM:  # Telegram is the source of truth
            row.display_name = display_name.value
            await self._session.flush()
        return _to_user(row)

    async def get(self, user_id: UserId) -> User | None:
        row = await self._session.get(UserRow, user_id)
        return None if row is None else _to_user(row)

    async def _find(self, identity: ExternalIdentity) -> UserRow | None:
        return await self._session.scalar(
            select(UserRow)
            .join(AuthIdentityRow, AuthIdentityRow.user_id == UserRow.id)
            .where(
                AuthIdentityRow.provider == identity.provider,
                AuthIdentityRow.provider_user_id == identity.provider_user_id,
            )
        )

    async def _create(self, identity: ExternalIdentity, display_name: DisplayName) -> UserId | None:
        """Insert the user and identity; None (and no new rows) if the identity already exists.

        The user row must exist before the identity (foreign key), so a sign-in that loses
        the race on the identity deletes its own user row again, in the same transaction.
        """
        inserted = await self._session.execute(
            insert(UserRow).values(display_name=display_name.value).returning(UserRow.id)
        )
        user_id = UserId(inserted.scalar_one())
        claimed = await self._session.scalar(
            pg_insert(AuthIdentityRow)
            .values(
                provider=identity.provider,
                provider_user_id=identity.provider_user_id,
                user_id=user_id,
            )
            .on_conflict_do_nothing(index_elements=["provider", "provider_user_id"])
            .returning(AuthIdentityRow.user_id)
        )
        if claimed is None:
            await self._session.execute(delete(UserRow).where(UserRow.id == user_id))
            return None
        return user_id


def _to_user(row: UserRow) -> User:
    return User(UserId(row.id), DisplayName(row.display_name))


class SqlSessionTokens:
    """Opaque random tokens. Only their SHA-256 hash is stored, never the token itself."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def issue(self, user_id: UserId, expires_at: datetime) -> str:
        token = secrets.token_urlsafe(32)
        await self._session.execute(
            insert(SessionRow).values(
                token_hash=_hash_token(token), user_id=user_id, expires_at=expires_at
            )
        )
        return token

    async def resolve(self, token: str, now: datetime) -> UserId | None:
        user_id = await self._session.scalar(
            select(SessionRow.user_id).where(
                SessionRow.token_hash == _hash_token(token), SessionRow.expires_at > now
            )
        )
        return None if user_id is None else UserId(user_id)

    async def revoke(self, token: str) -> None:
        await self._session.execute(
            delete(SessionRow).where(SessionRow.token_hash == _hash_token(token))
        )


def _hash_token(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()
