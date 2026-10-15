import socket
from collections.abc import Iterator
from dataclasses import dataclass
from uuid import uuid4

import pytest
from confluent_kafka import Consumer, TopicPartition
from confluent_kafka.admin import AdminClient, NewTopic
from confluent_kafka.schema_registry import Schema, SchemaRegistryClient
from testcontainers.core.container import DockerContainer
from testcontainers.core.network import Network
from testcontainers.core.wait_strategies import HttpWaitStrategy, LogMessageWaitStrategy

# The same images as docker-compose.yml, so the tests run against what the stack runs.
KAFKA_IMAGE = "apache/kafka:4.3.1"
SCHEMA_REGISTRY_IMAGE = "confluentinc/cp-schema-registry:8.3.2"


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


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture(scope="session")
def kafka_stack() -> Iterator[KafkaStack]:
    """One Kafka and one Schema Registry for the whole run; the tests use topics of their own."""
    host_port = _free_port()  # the broker advertises it to the host, so it must be known before the start
    with Network() as network:
        kafka = (
            DockerContainer(KAFKA_IMAGE)
            .with_network(network)
            .with_network_aliases("kafka")
            .with_bind_ports(9092, host_port)
            .with_env("KAFKA_NODE_ID", "1")
            .with_env("KAFKA_PROCESS_ROLES", "controller,broker")
            .with_env("KAFKA_LISTENERS", "PLAINTEXT://:9092,CONTROLLER://:9093,INTERNAL://:19092")
            .with_env("KAFKA_ADVERTISED_LISTENERS", f"PLAINTEXT://localhost:{host_port},INTERNAL://kafka:19092")
            .with_env("KAFKA_INTER_BROKER_LISTENER_NAME", "INTERNAL")
            .with_env("KAFKA_CONTROLLER_LISTENER_NAMES", "CONTROLLER")
            .with_env(
                "KAFKA_LISTENER_SECURITY_PROTOCOL_MAP", "CONTROLLER:PLAINTEXT,PLAINTEXT:PLAINTEXT,INTERNAL:PLAINTEXT"
            )
            .with_env("KAFKA_CONTROLLER_QUORUM_VOTERS", "1@localhost:9093")
            .with_env("KAFKA_OFFSETS_TOPIC_REPLICATION_FACTOR", "1")
            .with_env("KAFKA_TRANSACTION_STATE_LOG_REPLICATION_FACTOR", "1")
            .with_env("KAFKA_TRANSACTION_STATE_LOG_MIN_ISR", "1")
            .with_env("KAFKA_GROUP_INITIAL_REBALANCE_DELAY_MS", "0")
            .with_env("KAFKA_AUTO_CREATE_TOPICS_ENABLE", "false")
            .waiting_for(LogMessageWaitStrategy("Kafka Server started").with_startup_timeout(60))
        )
        schema_registry = (
            DockerContainer(SCHEMA_REGISTRY_IMAGE)
            .with_network(network)
            .with_exposed_ports(8081)
            .with_env("SCHEMA_REGISTRY_HOST_NAME", "schema-registry")
            .with_env("SCHEMA_REGISTRY_KAFKASTORE_BOOTSTRAP_SERVERS", "kafka:19092")
            .with_env("SCHEMA_REGISTRY_LISTENERS", "http://0.0.0.0:8081")
            .with_env("SCHEMA_REGISTRY_SCHEMA_COMPATIBILITY_LEVEL", "FULL_TRANSITIVE")
            .waiting_for(HttpWaitStrategy(8081, "/subjects").for_status_code(200).with_startup_timeout(90))
        )
        with kafka, schema_registry:
            registry_port = schema_registry.get_exposed_port(8081)
            yield KafkaStack(f"localhost:{host_port}", f"http://localhost:{registry_port}")


@pytest.fixture
def topic(kafka_stack: KafkaStack) -> str:
    """A topic of its own, so that the tests do not see each other's messages."""
    name = f"events-{uuid4().hex[:8]}"
    kafka_stack.create_topic(name)
    return name
