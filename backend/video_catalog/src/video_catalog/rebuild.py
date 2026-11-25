"""The main of the rebuild of the projection: python -m video_catalog.rebuild (`mise run rebuild`)."""

import asyncio

from sqlalchemy.ext.asyncio import create_async_engine

from video_catalog.infrastructure.postgres.projection_rebuild import rebuild_projection
from video_catalog.settings import ProjectionSettings


async def run_rebuild(settings: ProjectionSettings) -> int:
    engine = create_async_engine(settings.database_url)
    try:
        return await rebuild_projection(engine)
    finally:
        await engine.dispose()


def main() -> None:
    count = asyncio.run(run_rebuild(ProjectionSettings()))
    print(f"the projection of {count} videos is rebuilt from the event store")


if __name__ == "__main__":
    main()
