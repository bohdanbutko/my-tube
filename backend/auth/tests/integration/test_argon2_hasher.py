from argon2 import PasswordHasher

from auth.adapters.outbound.argon2_hasher import Argon2PasswordHasher


async def test_the_hash_is_argon2id_and_verifies_against_the_password():
    hashed = await Argon2PasswordHasher().hash("correct horse battery")

    assert hashed.startswith("$argon2id$")
    assert "correct horse" not in hashed
    assert PasswordHasher().verify(hashed, "correct horse battery")
