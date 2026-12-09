import asyncio
from collections.abc import Callable
from datetime import UTC, datetime
from uuid import uuid7

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from user.adapters.outbound.postgres.unit_of_work import PostgresUnitOfWork
from user.domain.profile import Profile

pytestmark = pytest.mark.integration

NOW = datetime(2026, 11, 26, 12, 0, 0, 123456, tzinfo=UTC)


@pytest.fixture
def unit_of_work(engine: AsyncEngine) -> Callable[[], PostgresUnitOfWork]:
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    return lambda: PostgresUnitOfWork(sessions)


async def test_a_profile_that_was_added_is_found_and_one_nobody_made_is_not(unit_of_work):
    profile = Profile.first(uuid7(), NOW)
    async with unit_of_work() as work:
        await work.profiles.add_if_absent(profile)
        await work.commit()

    async with unit_of_work() as work:
        assert await work.profiles.find(profile.user_id) == profile
        assert await work.profiles.find(uuid7()) is None


async def test_adding_a_profile_again_does_not_overwrite_what_the_user_wrote(unit_of_work):
    first = Profile.first(uuid7(), NOW)
    edited = first.described("Ada", "Hello.")
    async with unit_of_work() as work:
        await work.profiles.add_if_absent(first)
        await work.profiles.save(edited)
        await work.commit()

    async with unit_of_work() as work:
        await work.profiles.add_if_absent(first)  # the event of the sign-up, delivered again
        await work.commit()

    async with unit_of_work() as work:
        assert await work.profiles.find(first.user_id) == edited


async def test_saving_a_profile_that_is_not_there_makes_it_and_keeps_the_first_creation_time(unit_of_work):
    profile = Profile.first(uuid7(), NOW).described("Ada", "")
    async with unit_of_work() as work:
        await work.profiles.save(profile)
        await work.commit()
    later = Profile(profile.user_id, "Ada L.", "", None, NOW.replace(year=2030))
    async with unit_of_work() as work:
        await work.profiles.save(later)
        await work.commit()

    async with unit_of_work() as work:
        found = await work.profiles.find(profile.user_id)
        assert found is not None
        assert (found.display_name, found.created_at) == ("Ada L.", NOW)


async def test_leaving_without_a_commit_saves_nothing(unit_of_work):
    profile = Profile.first(uuid7(), NOW)
    async with unit_of_work() as work:
        await work.profiles.add_if_absent(profile)

    async with unit_of_work() as work:
        assert await work.profiles.find(profile.user_id) is None


async def test_a_profile_that_is_looked_at_to_be_changed_is_held_until_the_change_is_done(unit_of_work):
    profile = Profile.first(uuid7(), NOW)
    async with unit_of_work() as work:
        await work.profiles.add_if_absent(profile)
        await work.commit()

    async def looks_to_change() -> Profile | None:
        async with unit_of_work() as second:
            return await second.profiles.find(profile.user_id, lock=True)

    async with unit_of_work() as first:
        await first.profiles.find(profile.user_id, lock=True)
        waiting = asyncio.create_task(looks_to_change())
        done, _ = await asyncio.wait({waiting}, timeout=0.5)
        assert not done  # the second one waits for the first: it must see what the first changed
        await first.commit()

    assert await asyncio.wait_for(waiting, timeout=5) == profile
