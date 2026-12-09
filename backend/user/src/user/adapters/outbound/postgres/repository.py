from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from user.adapters.outbound.postgres.tables import profiles
from user.domain.profile import Profile


class PostgresProfiles:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def find(self, user_id: UUID, lock: bool = False) -> Profile | None:
        query = select(profiles).where(profiles.c.user_id == user_id)
        row = (await self._session.execute(query.with_for_update() if lock else query)).mappings().first()
        if row is None:
            return None
        return Profile(row["user_id"], row["display_name"], row["bio"], row["avatar_key"], row["created_at"])

    async def add_if_absent(self, profile: Profile) -> None:
        await self._session.execute(insert(profiles).values(**_columns(profile)).on_conflict_do_nothing())

    async def save(self, profile: Profile) -> None:
        columns = _columns(profile)
        changes = {name: value for name, value in columns.items() if name not in ("user_id", "created_at")}
        statement = insert(profiles).values(**columns)
        await self._session.execute(statement.on_conflict_do_update(index_elements=[profiles.c.user_id], set_=changes))


def _columns(profile: Profile) -> dict:
    return {
        "user_id": profile.user_id,
        "display_name": profile.display_name,
        "bio": profile.bio,
        "avatar_key": profile.avatar_key,
        "created_at": profile.created_at,
    }
