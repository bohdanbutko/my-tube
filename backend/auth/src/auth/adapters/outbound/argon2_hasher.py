import asyncio

from argon2 import PasswordHasher


class Argon2PasswordHasher:
    """argon2id with the defaults of the library (the recommended parameters)."""

    def __init__(self) -> None:
        self._hasher = PasswordHasher()

    async def hash(self, password: str) -> str:
        # hashing is made slow on purpose; a thread keeps the event loop free for other requests
        return await asyncio.to_thread(self._hasher.hash, password)
