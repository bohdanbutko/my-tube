from dataclasses import dataclass

from confluent_kafka import Consumer, TopicPartition
from confluent_kafka.admin import AdminClient, NewTopic
from confluent_kafka.schema_registry import Schema, SchemaRegistryClient


@dataclass(frozen=True)
class KafkaStack:
    bootstrap_servers: str
    registry_url: str

    def create_topic(self, name: str, partitions: int = 1) -> None:
        admin = AdminClient({"bootstrap.servers": self.bootstrap_servers})  # must outlive the request
        futures = admin.create_topics([NewTopic(name, num_partitions=partitions, replication_factor=1)])
        futures[name].result(timeout=30)

    def register_schema(self, subject: str, schema: str) -> None:
        """What the explicit registration step does in CI or at deploy."""
        SchemaRegistryClient({"url": self.registry_url}).register_schema(subject, Schema(schema, "AVRO"))

    def message_count(self, topic: str) -> int:
        """How many messages the topic (of one partition) holds."""
        consumer = Consumer({"bootstrap.servers": self.bootstrap_servers, "group.id": "message-count"})
        try:
            low, high = consumer.get_watermark_offsets(TopicPartition(topic, 0), timeout=10, cached=False)
        finally:
            consumer.close()
        return high - low
