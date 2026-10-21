"""Writes openapi.json, the OpenAPI document of the service, from which the client is generated.

The application is created with throwaway settings: the document depends on neither a database, a storage, nor auth.
Run it with `mise run openapi`.
"""

import os
from pathlib import Path

SPEC = Path(__file__).parents[1] / "openapi.json"


def main() -> None:
    for name in [name for name in os.environ if name.startswith("VIDEO_UPLOADING_")]:
        del os.environ[name]  # the document must not depend on the .env of whoever runs this
    os.environ.update(
        {
            "VIDEO_UPLOADING_DATABASE_URL": "postgresql+psycopg://openapi:openapi@localhost/openapi",
            "VIDEO_UPLOADING_JWKS_URL": "http://localhost/.well-known/jwks.json",
            "VIDEO_UPLOADING_STORAGE_ENDPOINT": "http://localhost:9000",
            "VIDEO_UPLOADING_STORAGE_ACCESS_KEY": "openapi",
            "VIDEO_UPLOADING_STORAGE_SECRET_KEY": "openapi",
            "OTEL_SDK_DISABLED": "true",
        }
    )

    from video_uploading.adapters.inbound.http.openapi import render_openapi
    from video_uploading.bootstrap import create_app

    SPEC.write_text(render_openapi(create_app()))
    print(f"written: {SPEC}")


if __name__ == "__main__":
    main()
