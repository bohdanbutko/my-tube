"""Writes openapi.json, the OpenAPI document of the service, from which the client is generated.

The application is created with throwaway settings: the document depends on neither a database nor a storage.
Run it with `mise run openapi`.
"""

import os
from pathlib import Path

SPEC = Path(__file__).parents[1] / "openapi.json"


def main() -> None:
    for name in [name for name in os.environ if name.startswith("USER_")]:
        del os.environ[name]  # the document must not depend on the .env of whoever runs this
    os.environ["USER_DATABASE_URL"] = "postgresql+psycopg://openapi:openapi@localhost/openapi"
    os.environ["USER_JWKS_URL"] = "http://auth.invalid/.well-known/jwks.json"
    os.environ["USER_STORAGE_ENDPOINT"] = "http://storage.invalid:9000"
    os.environ["USER_STORAGE_ACCESS_KEY"] = "openapi"
    os.environ["USER_STORAGE_SECRET_KEY"] = "openapi"
    os.environ["OTEL_SDK_DISABLED"] = "true"

    from user.adapters.inbound.http.openapi import render_openapi
    from user.bootstrap import create_app

    SPEC.write_text(render_openapi(create_app()))
    print(f"written: {SPEC}")


if __name__ == "__main__":
    main()
