"""Writes openapi.json, the OpenAPI document of the service, from which the client is generated.

The application is created with throwaway settings: the document depends on neither a database nor a key.
Run it with `mise run openapi`.
"""

import os
import tempfile
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

SPEC = Path(__file__).parents[1] / "openapi.json"


def main() -> None:
    key = ec.generate_private_key(ec.SECP256R1()).private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    with tempfile.TemporaryDirectory() as directory:
        key_file = Path(directory) / "jwt-private.pem"
        key_file.write_bytes(key)
        for name in [name for name in os.environ if name.startswith("AUTH_")]:
            del os.environ[name]  # the document must not depend on the .env of whoever runs this
        os.environ["AUTH_DATABASE_URL"] = "postgresql+psycopg://openapi:openapi@localhost/openapi"
        os.environ["AUTH_JWT_PRIVATE_KEY_FILE"] = str(key_file)
        os.environ["OTEL_SDK_DISABLED"] = "true"

        from auth.adapters.inbound.http.openapi import render_openapi
        from auth.bootstrap import create_app

        SPEC.write_text(render_openapi(create_app()))
    print(f"written: {SPEC}")


if __name__ == "__main__":
    main()
