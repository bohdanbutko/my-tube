from datetime import UTC, datetime
from uuid import UUID, uuid7

import pytest
from in_memory import InMemoryAvatarStorage, InMemoryDatabase, InMemoryUnitOfWork

from user.application.confirm_avatar import ConfirmAvatar
from user.application.create_profile import CreateProfile
from user.application.errors import AvatarNotUploaded, InvalidAvatar
from user.application.get_profile import GetProfile
from user.application.start_avatar_upload import MAX_AVATAR_SIZE, StartAvatarUpload, pending_key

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


def pictures_of(storage: InMemoryAvatarStorage, user: UUID) -> list[str]:
    return [key for key in storage.objects if key.startswith(f"{user}/")]


async def sent(start: StartAvatarUpload, storage: InMemoryAvatarStorage, user: UUID = ADA, size: int = 1000) -> str:
    """What a client does: asks for a URL, sends the file; the key goes to the confirmation."""
    key = start(user, "image/png", size).key
    storage.objects[key] = size
    return key


@pytest.mark.parametrize("content_type", ["image/jpeg", "image/png", "image/webp"])
async def test_an_upload_of_a_picture_gets_the_place_of_the_user_and_a_url_for_exactly_that_file(start, content_type):
    upload = start(ADA, content_type, 1000)

    assert upload.key == pending_key(ADA)
    assert upload.url.endswith(upload.key)
    assert upload.headers == {"Content-Type": content_type}


async def test_a_user_has_one_place_for_a_picture_on_its_way_so_what_is_never_confirmed_does_not_pile_up(start):
    assert start(ADA, "image/png", 1000).key == start(ADA, "image/png", 1000).key
    assert start(ADA, "image/png", 1000).key != start(GRACE, "image/png", 1000).key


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


async def test_the_confirmation_copies_the_picture_to_a_key_of_its_own_and_makes_it_the_avatar(
    start, confirm, storage, database, profiles
):
    sent_key = await sent(start, storage)

    profile = await confirm(ADA, sent_key)

    assert profile.avatar_key is not None
    assert profile.avatar_key.startswith(f"{ADA}/") and profile.avatar_key != sent_key
    assert storage.objects[profile.avatar_key] == 1000
    assert await avatar_of(database, ADA) == profile.avatar_key


async def test_the_confirmation_asked_again_gives_the_same_picture_and_leaves_one_of_them(
    start, confirm, storage, database, profiles
):
    sent_key = await sent(start, storage)

    await confirm(ADA, sent_key)
    again = await confirm(ADA, sent_key)

    assert pictures_of(storage, ADA) == [again.avatar_key]  # the copy before is deleted, nothing points to it


@pytest.mark.parametrize("size", [None, 0, MAX_AVATAR_SIZE + 1], ids=["nothing-there", "empty", "too-big"])
async def test_a_picture_that_was_not_uploaded_or_is_not_a_picture_of_a_sane_size_is_not_made_the_avatar(
    confirm, storage, database, profiles, size
):
    if size is not None:
        storage.objects[pending_key(ADA)] = size  # the storage refuses a body of another length, this is a second line

    with pytest.raises(AvatarNotUploaded):
        await confirm(ADA, pending_key(ADA))

    assert await avatar_of(database, ADA) is None


@pytest.mark.parametrize(
    "key",
    [pending_key(GRACE), f"{GRACE}/{uuid7()}", f"{ADA}/{uuid7()}"],
    ids=["theirs-on-its-way", "theirs", "an-avatar"],
)
async def test_only_the_picture_on_its_way_of_the_user_can_be_made_their_avatar(
    confirm, storage, database, profiles, key
):
    storage.objects[key] = 1000

    with pytest.raises(InvalidAvatar) as refused:
        await confirm(ADA, key)

    assert refused.value.field == "key"
    assert await avatar_of(database, ADA) is None


async def test_a_user_whose_profile_is_not_there_yet_gets_it_with_the_avatar(start, confirm, storage, database):
    avatar = (await confirm(ADA, await sent(start, storage))).avatar_key

    assert await avatar_of(database, ADA) == avatar


async def test_a_new_avatar_takes_the_place_of_the_old_one_and_the_old_picture_is_deleted(
    start, confirm, storage, database, profiles
):
    old = (await confirm(ADA, await sent(start, storage))).avatar_key

    new = (await confirm(ADA, await sent(start, storage))).avatar_key

    assert await avatar_of(database, ADA) == new != old
    assert pictures_of(storage, ADA) == [new]


async def test_a_storage_that_cannot_delete_does_not_undo_the_new_avatar(start, confirm, storage, database, profiles):
    await confirm(ADA, await sent(start, storage))
    storage.delete_fails = True

    new = (await confirm(ADA, await sent(start, storage))).avatar_key

    assert await avatar_of(database, ADA) == new


async def test_when_the_profile_cannot_be_saved_the_copy_of_the_picture_is_not_left_behind(
    start, storage, database, profiles
):
    sent_key = await sent(start, storage)
    failing = ConfirmAvatar(lambda: InMemoryUnitOfWork(database, commit_fails=True), storage, lambda: NOW)

    with pytest.raises(ConnectionError):
        await failing(ADA, sent_key)

    assert pictures_of(storage, ADA) == []  # nothing points to it, and every failed try would leave another
    assert await avatar_of(database, ADA) is None
