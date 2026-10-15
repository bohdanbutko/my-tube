"""The main of the `auth-outbox-publisher` container: python -m auth.outbox_publisher."""

from mytube_common.kafka import load_schemas
from mytube_common.outbox import run_outbox_publisher

from auth.settings import PublisherSettings


def main() -> None:
    settings = PublisherSettings()
    schemas = {}
    for topic_dir in sorted(path for path in settings.schemas_dir.iterdir() if path.is_dir()):
        schemas |= load_schemas(topic_dir)
    run_outbox_publisher(
        database_url=settings.database_url,
        bootstrap_servers=settings.kafka_bootstrap_servers,
        registry_url=settings.schema_registry_url,
        schemas=schemas,
    )


if __name__ == "__main__":
    main()
