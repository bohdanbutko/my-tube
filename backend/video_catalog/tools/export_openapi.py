"""Writes openapi.json, the OpenAPI document of the service, from which the client is generated.

The application is created with throwaway settings: the document depends on neither a database nor a broker.
Run it with `mise run openapi`.
"""

import os
from pathlib import Path

SPEC = Path(__file__).parents[1] / "openapi.json"


def main() -> None:
    for name in [name for name in os.environ if name.startswith("VIDEO_CATALOG_")]:
        del os.environ[name]  # the document must not depend on the .env of whoever runs this
    os.environ["VIDEO_CATALOG_DATABASE_URL"] = "postgresql+psycopg://openapi:openapi@localhost/openapi"
    os.environ["VIDEO_CATALOG_JWKS_URL"] = "http://auth.invalid/.well-known/jwks.json"

    from video_catalog.bootstrap import create_app
    from video_catalog.presentation.http.openapi import render_openapi

    SPEC.write_text(render_openapi(create_app()))
    print(f"written: {SPEC}")


if __name__ == "__main__":
    main()
