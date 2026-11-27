import hmac

from auth.domain.secret import hash_secret


class ConfiguredServiceClients:
    """The services that may ask `auth` for a token: a client id and the hash of its secret, from the configuration."""

    def __init__(self, secret_hashes: dict[str, str]):
        self._secret_hashes = secret_hashes

    def verify(self, client_id: str, secret: str) -> bool:
        return hmac.compare_digest(hash_secret(secret), self._secret_hashes.get(client_id, ""))
