import pytest

from auth.adapters.outbound.configured_service_clients import ConfiguredServiceClients
from auth.domain.secret import hash_secret


@pytest.mark.parametrize(
    ("client_id", "secret", "known"),
    [("notification", "its-secret", True), ("notification", "wrong", False), ("user", "its-secret", False)],
)
def test_a_client_is_known_by_the_hash_of_its_secret(client_id: str, secret: str, known: bool):
    clients = ConfiguredServiceClients({"notification": hash_secret("its-secret")})

    assert clients.verify(client_id, secret) is known
