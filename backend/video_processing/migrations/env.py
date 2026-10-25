import os

from alembic import context
from sqlalchemy import create_engine

from video_processing.adapters.outbound.postgres.tables import metadata

config = context.config
# Alembic runs synchronously; the psycopg driver of the URL serves both modes.
url = config.get_main_option("sqlalchemy.url") or os.environ["VIDEO_PROCESSING_DATABASE_URL"]

with create_engine(url).connect() as connection:
    context.configure(connection=connection, target_metadata=metadata)
    with context.begin_transaction():
        context.run_migrations()
