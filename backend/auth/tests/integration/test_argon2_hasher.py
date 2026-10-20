from argon2 import PasswordHasher
from in_memory import PASSWORD

from auth.adapters.outbound.argon2_hasher import Argon2PasswordHasher


async def test_the_hash_is_argon2id_and_verifies_against_the_password():
    hashed = await Argon2PasswordHasher().hash(PASSWORD)

    assert hashed.startswith("$argon2id$")
    assert "correct horse" not in hashed
    assert PasswordHasher().verify(hashed, PASSWORD)


async def test_a_hash_verifies_only_against_its_own_password():
    hasher = Argon2PasswordHasher()
    hashed = await hasher.hash(PASSWORD)

    assert await hasher.verify(hashed, PASSWORD) is True
    assert await hasher.verify(hashed, "wrong horse battery") is False
