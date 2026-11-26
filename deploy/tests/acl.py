#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.14"
# dependencies = []
# ///
"""E12-S7: the topic `password-resets` (it carries the secret of a reset link) is written by `auth` and read by
`notification`, and by nobody else; a client without a login reads nothing.

Each try is made as the user of a workload (its own Secret has the password), from inside a pod of the cluster, with
the Kafka client of the image.
"""

import base64
import subprocess
import sys

CONTEXT, NAMESPACE = "kind-my-tube", "my-tube"
TOPIC = "password-resets"

# Runs in a pod: `python -c TRY <action> <topic> [<user> <password>]`; prints ok, denied, or unreachable.
TRY = r"""
import sys
from confluent_kafka import Consumer, KafkaError, Producer, TopicPartition

action, topic, *login = sys.argv[1:]
config = {"bootstrap.servers": "kafka-kafka-bootstrap:9092", "socket.timeout.ms": 6000}
if login:
    config |= {"security.protocol": "SASL_PLAINTEXT", "sasl.mechanism": "SCRAM-SHA-512",
               "sasl.username": login[0], "sasl.password": login[1]}

def verdict(error):
    if error is None:
        return "ok"
    if error.code() in (KafkaError.TOPIC_AUTHORIZATION_FAILED, KafkaError.SASL_AUTHENTICATION_FAILED):
        return "denied"
    return "unreachable"

if action == "write":
    result = []
    producer = Producer(config | {"message.timeout.ms": 8000})
    producer.produce(topic, b"acl-test", on_delivery=lambda error, _message: result.append(verdict(error)))
    producer.flush(10)
    print(result[0] if result else "unreachable")
else:
    # No commits, so the answers about the right on the group (the client asks for the coordinator anyway) are not
    # the verdict: only the topic is. The end of the partition counts as a clean read.
    consumer = Consumer(config | {"group.id": "acl-test", "enable.auto.commit": False, "enable.partition.eof": True})
    found = "unreachable"
    try:
        error = consumer.list_topics(topic, timeout=10).topics[topic].error
    except Exception:
        print(found)
        sys.exit()
    if error is not None:
        print(verdict(error))
        sys.exit()
    consumer.assign([TopicPartition(topic, 0, 0)])
    for _ in range(15):
        message = consumer.poll(1)
        if message is None:
            continue
        if message.error() and message.error().code() == KafkaError.GROUP_AUTHORIZATION_FAILED:
            continue
        if not message.error():
            found = "ok"
        elif message.error().code() == KafkaError._PARTITION_EOF:
            found = "ok"
        else:
            found = verdict(message.error())
        break
    print(found)
"""


def kubectl(*args: str, stdin: str | None = None) -> str:
    result = subprocess.run(
        ["kubectl", "--context", CONTEXT, "--namespace", NAMESPACE, *args],
        input=stdin, capture_output=True, text=True, check=True,
    )  # fmt: skip
    return result.stdout.strip()


def password_of(user: str) -> str:
    return base64.b64decode(kubectl("get", "secret", user, "-o", "jsonpath={.data.password}")).decode()


def pod_of(workload: str) -> str:
    return kubectl(
        "get", "pods", "-l", f"app.kubernetes.io/name={workload}", "-o", "jsonpath={.items[0].metadata.name}"
    )


def attempt(action: str, topic: str, user: str | None) -> str:
    """What happens when `user` (None: nobody) does `action` on `topic`."""
    login = [user, password_of(user)] if user else []
    out = kubectl("exec", pod_of("auth-outbox-publisher"), "--", "python", "-c", TRY, action, topic, *login)
    return out.splitlines()[-1]


CASES = [
    # (user, action, topic, expected)
    ("auth-outbox-publisher", "write", TOPIC, "ok"),
    ("notification-consumer", "read", TOPIC, "ok"),
    ("notification-consumer", "write", TOPIC, "denied"),
    ("video-catalog-consumer", "read", TOPIC, "denied"),
    ("video-catalog-consumer", "write", TOPIC, "denied"),
    ("user-consumer", "read", TOPIC, "denied"),
    ("video-uploading-outbox-publisher", "write", TOPIC, "denied"),
    ("video-catalog-consumer", "read", "video-uploads", "ok"),  # what it may read is not shut
    (None, "read", TOPIC, "not ok"),  # nobody: refused or not even let in
]


def main() -> None:
    failed = 0
    for user, action, topic, expected in CASES:
        got = attempt(action, topic, user)
        good = got != "ok" if expected == "not ok" else got == expected
        failed += not good
        print(f"{'ok' if good else 'FAILED'}: {user or 'nobody'} {action}s {topic}: {got} (expected {expected})")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
