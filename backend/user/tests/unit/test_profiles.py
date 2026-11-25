from datetime import UTC, datetime
from uuid import UUID

import pytest
from in_memory import InMemoryDatabase, InMemoryUnitOfWork

from user.application.change_profile import ChangeProfile
from user.application.create_profile import CreateProfile
from user.application.get_profile import GetProfile
from user.domain.errors import InvalidProfile

ADA = UUID("0191a0de-0000-7000-8000-0000000000aa")
NOW = datetime(2026, 11, 26, 12, 0, tzinfo=UTC)


@pytest.fixture
def database() -> InMemoryDatabase:
    return InMemoryDatabase()


@pytest.fixture
def create(database) -> CreateProfile:
    return CreateProfile(lambda: InMemoryUnitOfWork(database), lambda: NOW)


@pytest.fixture
def change(database) -> ChangeProfile:
    return ChangeProfile(lambda: InMemoryUnitOfWork(database), lambda: NOW)


@pytest.fixture
def get(database) -> GetProfile:
    return GetProfile(lambda: InMemoryUnitOfWork(database))


async def test_a_new_user_gets_a_profile_with_a_name_that_does_not_give_the_email_away(create, get):
    await create(ADA)

    profile = await get(ADA)
    assert profile is not None
    assert profile.display_name == f"user-{ADA.hex[-6:]}"
    assert (profile.bio, profile.avatar_key, profile.created_at) == ("", None, NOW)


async def test_the_same_event_again_leaves_a_profile_that_was_edited_as_it_is(create, change, get):
    await create(ADA)
    await change(ADA, "Ada Lovelace", "I wrote the first program.")

    await create(ADA)

    profile = await get(ADA)
    assert profile is not None
    assert (profile.display_name, profile.bio) == ("Ada Lovelace", "I wrote the first program.")


async def test_a_profile_nobody_made_is_not_found(get):
    assert await get(ADA) is None


async def test_the_user_changes_the_name_and_the_bio_and_they_are_trimmed(create, change, get):
    await create(ADA)

    await change(ADA, "  Ada  ", "  Hello.  ")

    profile = await get(ADA)
    assert profile is not None
    assert (profile.display_name, profile.bio) == ("Ada", "Hello.")


async def test_a_user_whose_profile_is_not_there_yet_gets_it_when_they_first_edit(change, get):
    """The event of the sign-up may be a moment behind the first request of a user."""
    await change(ADA, "Ada", "")

    profile = await get(ADA)
    assert profile is not None and profile.display_name == "Ada"


@pytest.mark.parametrize(
    ("name", "bio", "field"),
    [("", "", "display_name"), ("   ", "", "display_name"), ("x" * 51, "", "display_name"), ("Ada", "x" * 501, "bio")],
    ids=["empty-name", "blank-name", "long-name", "long-bio"],
)
async def test_a_name_has_1_to_50_characters_and_a_bio_at_most_500_and_nothing_is_saved_otherwise(
    create, change, get, name, bio, field
):
    await create(ADA)
    before = await get(ADA)

    with pytest.raises(InvalidProfile) as refused:
        await change(ADA, name, bio)

    assert refused.value.field == field
    assert await get(ADA) == before


async def test_the_longest_name_and_bio_are_allowed(change, get):
    await change(ADA, "x" * 50, "y" * 500)

    profile = await get(ADA)
    assert profile is not None and (len(profile.display_name), len(profile.bio)) == (50, 500)
