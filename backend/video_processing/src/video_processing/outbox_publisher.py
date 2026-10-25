"""The main of the `video-processing-outbox-publisher` container: python -m video_processing.outbox_publisher."""

from mytube_common.kafka import load_schemas
from mytube_common.outbox import OutboxPublisherConfig, run_outbox_publisher

from video_processing.settings import PublisherSettings


def main() -> None:
    settings = PublisherSettings()
    run_outbox_publisher(
        OutboxPublisherConfig(
            database_url=settings.database_url,
            bootstrap_servers=settings.kafka_bootstrap_servers,
            registry_url=settings.schema_registry_url,
            schemas=load_schemas(settings.schemas_dir),  # schemas/<topic>/<Record>.avsc
        )
    )


if __name__ == "__main__":
    main()
