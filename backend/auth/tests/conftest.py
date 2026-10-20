import os

import pytest

from auth.settings import Settings

pytest_plugins = ["mytube_common.testing.postgres", "mytube_common.testing.kafka"]


@pytest.fixture(autouse=True)
def _no_telemetry(monkeypatch):
    # create_app sets up OpenTelemetry; the tests must not try to send spans anywhere
    monkeypatch.setenv("OTEL_SDK_DISABLED", "true")


@pytest.fixture(autouse=True)
def _clean_auth_env(monkeypatch, tmp_path_factory, private_key_pem):
    for name in list(os.environ):
        if name.startswith(Settings.model_config["env_prefix"]):
            monkeypatch.delenv(name)
    # the one setting without a default; the engine connects only when it is used
    monkeypatch.setenv("AUTH_DATABASE_URL", "postgresql+psycopg://auth:auth@localhost/auth")
    key_file = tmp_path_factory.getbasetemp() / "jwt-private.pem"
    key_file.write_text(private_key_pem)
    monkeypatch.setenv("AUTH_JWT_PRIVATE_KEY_FILE", str(key_file))


@pytest.fixture(scope="session")
def private_key_pem() -> str:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    key = ec.generate_private_key(ec.SECP256R1())
    return key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()
