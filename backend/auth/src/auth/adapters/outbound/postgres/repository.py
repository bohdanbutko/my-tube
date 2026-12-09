from datetime import datetime
from uuid import UUID

from psycopg.errors import UniqueViolation
from sqlalchemy import RowMapping, case, delete, insert, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from auth.adapters.outbound.postgres.tables import (
    EMAIL_UNIQUE,
    accounts,
    attempt_counters,
    password_reset_tokens,
    refresh_tokens,
)
from auth.application.errors import EmailAlreadyRegistered
from auth.application.ports import Limit
from auth.domain.account import Account
from auth.domain.email import Email
from auth.domain.password_reset_token import PasswordResetToken
from auth.domain.refresh_token import RefreshToken


def _to_account(row: RowMapping) -> Account:
    return Account(row["id"], Email(row["email"]), row["password_hash"], row["created_at"])


def _email_is_taken(error: IntegrityError) -> bool:
    return isinstance(error.orig, UniqueViolation) and error.orig.diag.constraint_name == EMAIL_UNIQUE


class PostgresAccountRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def find_by_email(self, email: Email) -> Account | None:
        row = (await self._session.execute(select(accounts).where(accounts.c.email == email.value))).mappings().first()
        return None if row is None else _to_account(row)

    async def find_by_id(self, account_id: UUID) -> Account | None:
        row = (await self._session.execute(select(accounts).where(accounts.c.id == account_id))).mappings().first()
        return None if row is None else _to_account(row)

    async def update(self, account: Account) -> None:
        try:
            await self._session.execute(
                update(accounts)
                .where(accounts.c.id == account.id)
                .values(email=account.email.value, password_hash=account.password_hash)
            )
        except IntegrityError as error:
            if _email_is_taken(error):
                raise EmailAlreadyRegistered from error
            raise

    async def add(self, account: Account) -> None:
        try:
            await self._session.execute(
                insert(accounts).values(
                    id=account.id,
                    email=account.email.value,
                    password_hash=account.password_hash,
                    created_at=account.created_at,
                )
            )
        except IntegrityError as error:
            # Two sign-ups with the same email at the same moment both pass the check of the use case:
            # the constraint of the database is what stops the second one.
            if _email_is_taken(error):
                raise EmailAlreadyRegistered from error
            raise


class PostgresRefreshTokenRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, token: RefreshToken) -> None:
        await self._session.execute(
            insert(refresh_tokens).values(
                id=token.id,
                account_id=token.account_id,
                token_hash=token.token_hash,
                created_at=token.created_at,
                expires_at=token.expires_at,
                revoked_at=token.revoked_at,
                replaced_by=token.replaced_by,
            )
        )

    async def find_by_hash(self, token_hash: str) -> RefreshToken | None:
        row = (
            (
                await self._session.execute(
                    # Two refreshes with the same token at the same moment: the second waits and finds it revoked.
                    select(refresh_tokens).where(refresh_tokens.c.token_hash == token_hash).with_for_update()
                )
            )
            .mappings()
            .first()
        )
        if row is None:
            return None
        return RefreshToken(
            row["id"],
            row["account_id"],
            row["token_hash"],
            row["created_at"],
            row["expires_at"],
            row["revoked_at"],
            row["replaced_by"],
        )

    async def update(self, token: RefreshToken) -> None:
        await self._session.execute(
            update(refresh_tokens)
            .where(refresh_tokens.c.id == token.id)
            .values(revoked_at=token.revoked_at, replaced_by=token.replaced_by)
        )

    async def delete_expired(self, now: datetime) -> int:
        result = await self._session.execute(delete(refresh_tokens).where(refresh_tokens.c.expires_at <= now))
        return result.rowcount  # ty: ignore[unresolved-attribute]

    async def revoke_all_of(self, account_id: UUID, now: datetime) -> None:
        await self._session.execute(
            update(refresh_tokens)
            .where(refresh_tokens.c.account_id == account_id, refresh_tokens.c.revoked_at.is_(None))
            .values(revoked_at=now)
        )


class PostgresPasswordResetTokenRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, token: PasswordResetToken) -> None:
        await self._session.execute(
            insert(password_reset_tokens).values(
                id=token.id,
                account_id=token.account_id,
                token_hash=token.token_hash,
                created_at=token.created_at,
                expires_at=token.expires_at,
                used_at=token.used_at,
            )
        )

    async def is_usable(self, token_hash: str, now: datetime) -> bool:
        query = select(password_reset_tokens.c.id).where(
            password_reset_tokens.c.token_hash == token_hash,
            password_reset_tokens.c.used_at.is_(None),
            password_reset_tokens.c.expires_at > now,
        )
        return (await self._session.execute(query)).first() is not None

    async def delete_expired(self, now: datetime) -> int:
        expired = password_reset_tokens.c.expires_at <= now
        result = await self._session.execute(delete(password_reset_tokens).where(expired))
        return result.rowcount  # ty: ignore[unresolved-attribute]

    async def end_all_of(self, account_id: UUID, now: datetime) -> None:
        await self._session.execute(
            update(password_reset_tokens)
            .where(password_reset_tokens.c.account_id == account_id, password_reset_tokens.c.used_at.is_(None))
            .values(used_at=now)
        )

    async def use(self, token_hash: str, now: datetime) -> PasswordResetToken | None:
        # One statement checks and spends: of two requests with the same link the second finds the token used.
        row = (
            (
                await self._session.execute(
                    update(password_reset_tokens)
                    .where(
                        password_reset_tokens.c.token_hash == token_hash,
                        password_reset_tokens.c.used_at.is_(None),
                        password_reset_tokens.c.expires_at > now,
                    )
                    .values(used_at=now)
                    .returning(password_reset_tokens)
                )
            )
            .mappings()
            .first()
        )
        if row is None:
            return None
        return PasswordResetToken(
            row["id"], row["account_id"], row["token_hash"], row["created_at"], row["expires_at"], row["used_at"]
        )


class PostgresAttemptCounters:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def locked_until(self, key: str) -> datetime | None:
        return (
            await self._session.execute(select(attempt_counters.c.locked_until).where(attempt_counters.c.key == key))
        ).scalar_one_or_none()

    async def record(self, key: str, now: datetime, limit: Limit) -> None:
        counters = attempt_counters
        window_is_over = counters.c.window_started_at + limit.window <= now
        failures = case((window_is_over, 1), else_=counters.c.failures + 1)
        # One statement counts and locks: two attempts at the same moment are both counted.
        await self._session.execute(
            pg_insert(counters)
            .values(key=key, failures=1, window_started_at=now)
            .on_conflict_do_update(
                index_elements=[counters.c.key],
                set_={
                    "failures": failures,
                    "window_started_at": case((window_is_over, now), else_=counters.c.window_started_at),
                    "locked_until": case(
                        (failures >= limit.max_attempts, now + limit.lockout), else_=counters.c.locked_until
                    ),
                },
            )
        )

    async def clear(self, key: str) -> None:
        await self._session.execute(delete(attempt_counters).where(attempt_counters.c.key == key))

    async def delete_finished(self, started_before: datetime, now: datetime) -> int:
        counters = attempt_counters
        result = await self._session.execute(
            delete(counters).where(
                counters.c.window_started_at < started_before,
                or_(counters.c.locked_until.is_(None), counters.c.locked_until <= now),
            )
        )
        return result.rowcount  # ty: ignore[unresolved-attribute]
