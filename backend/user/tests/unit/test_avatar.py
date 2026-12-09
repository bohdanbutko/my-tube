from datetime import UTC, datetime
from uuid import UUID, uuid7

import pytest
from in_memory import InMemoryAvatarStorage, InMemoryDatabase, InMemoryUnitOfWork

from user.application.confirm_avatar import ConfirmAvatar
from user.application.create_profile import CreateProfile
from user.application.errors import AvatarNotUploaded, InvalidAvatar
from user.application.get_profile import GetProfile
from user.application.start_avatar_upload import MAX_AVATAR_SIZE, StartAvatarUpload

ADA = UUID("0191a0de-0000-7000-8000-0000000000aa")
GRACE = UUID("0191a0de-0000-7000-8000-0000000000bb")
NOW = datetime(2026, 11, 26, 12, 0, tzinfo=UTC)


@pytest.fixture
def database() -> InMemoryDatabase:
    return InMemoryDatabase()


@pytest.fixture
def storage() -> InMemoryAvatarStorage:
    return InMemoryAvatarStorage()


@pytest.fixture
def start(storage) -> StartAvatarUpload:
    return StartAvatarUpload(storage)


@pytest.fixture
def confirm(database, storage) -> ConfirmAvatar:
    return ConfirmAvatar(lambda: InMemoryUnitOfWork(database), storage, lambda: NOW)


@pytest.fixture
async def profiles(database) -> None:
    for user in (ADA, GRACE):
        await CreateProfile(lambda: InMemoryUnitOfWork(database), lambda: NOW)(user)


async def avatar_of(database, user: UUID) -> str | None:
    profile = await GetProfile(lambda: InMemoryUnitOfWork(database))(user)
    return profile.avatar_key if profile else None


@pytest.mark.parametrize("content_type", ["image/jpeg", "image/png", "image/webp"])
async def test_an_upload_of_a_picture_gets_a_key_of_the_user_and_a_url_for_exactly_that_file(start, content_type):
    upload = start(ADA, content_type, 1000)

    assert upload.key.startswith(f"{ADA}/")  # a user's pictures are under their own id
    assert upload.url.endswith(upload.key)
    assert upload.headers == {"Content-Type": content_type}


async def test_every_upload_is_a_key_of_its_own_so_a_new_picture_is_never_an_old_address(start):
    assert start(ADA, "image/png", 1000).key != start(ADA, "image/png", 1000).key


@pytest.mark.parametrize(
    ("content_type", "size", "field"),
    [
        ("image/gif", 1000, "content_type"),
        ("text/html", 1000, "content_type"),
        ("image/png", 0, "size"),
        ("image/png", MAX_AVATAR_SIZE + 1, "size"),
    ],
)
async def test_a_file_that_is_not_a_small_picture_of_a_known_kind_is_refused_before_any_url_is_made(
    start, content_type, size, field
):
    with pytest.raises(InvalidAvatar) as refused:
        start(ADA, content_type, size)

    assert refused.value.field == field


async def test_the_biggest_allowed_picture_is_accepted(start):
    assert start(ADA, "image/png", MAX_AVATAR_SIZE).key


async def test_after_the_upload_the_confirmation_makes_it_the_avatar_and_again_changes_nothing(
    start, confirm, storage, database, profiles
):
    upload = start(ADA, "image/png", 1000)
    storage.objects[upload.key] = 1000

    first = await confirm(ADA, upload.key)
    second = await confirm(ADA, upload.key)

    assert first.avatar_key == second.avatar_key == upload.key
    assert await avatar_of(database, ADA) == upload.key


@pytest.mark.parametrize("size", [None, 0, MAX_AVATAR_SIZE + 1], ids=["nothing-there", "empty", "too-big"])
async def test_a_picture_that_was_not_uploaded_or_is_not_a_picture_of_a_sane_size_is_not_made_the_avatar(
    start, confirm, storage, database, profiles, size
):
    upload = start(ADA, "image/png", 1000)
    if size is not None:
        storage.objects[upload.key] = size  # the storage refuses a body of another length, this is a second line

    with pytest.raises(AvatarNotUploaded):
        await confirm(ADA, upload.key)

    assert await avatar_of(database, ADA) is None


async def test_nobody_can_make_a_picture_of_somebody_else_their_avatar(confirm, storage, database, profiles):
    theirs = f"{GRACE}/{uuid7()}"
    storage.objects[theirs] = 1000

    with pytest.raises(InvalidAvatar) as refused:
        await confirm(ADA, theirs)

    assert refused.value.field == "key"
    assert await avatar_of(database, ADA) is None


async def test_a_user_whose_profile_is_not_there_yet_gets_it_with_the_avatar(start, confirm, storage, database):
    upload = start(ADA, "image/png", 1000)
    storage.objects[upload.key] = 1000

    await confirm(ADA, upload.key)

    assert await avatar_of(database, ADA) == upload.key


async def test_a_new_avatar_takes_the_place_of_the_old_one_and_the_old_picture_is_deleted(
    start, confirm, storage, database, profiles
):
    old, new = start(ADA, "image/png", 1000), start(ADA, "image/png", 1000)
    storage.objects.update({old.key: 1000, new.key: 1000})
    await confirm(ADA, old.key)

    await confirm(ADA, new.key)

    assert await avatar_of(database, ADA) == new.key
    assert old.key not in storage.objects
    assert new.key in storage.objects


async def test_the_same_picture_confirmed_again_is_not_deleted(start, confirm, storage, database, profiles):
    upload = start(ADA, "image/png", 1000)
    storage.objects[upload.key] = 1000

    await confirm(ADA, upload.key)
    await confirm(ADA, upload.key)

    assert upload.key in storage.objects


async def test_a_storage_that_cannot_delete_does_not_undo_the_new_avatar(start, confirm, storage, database, profiles):
    old, new = start(ADA, "image/png", 1000), start(ADA, "image/png", 1000)
    storage.objects.update({old.key: 1000, new.key: 1000})
    await confirm(ADA, old.key)
    storage.delete_fails = True

    await confirm(ADA, new.key)

    assert await avatar_of(database, ADA) == new.key
