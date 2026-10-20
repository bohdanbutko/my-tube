import asyncio

import pytest
from confluent_kafka import KafkaException

from mytube_common.kafka.broker import settle_delivery


async def test_a_delivered_message_resolves_the_future():
    future = asyncio.get_running_loop().create_future()

    settle_delivery(future, None)

    assert future.result() is None


async def test_a_failed_delivery_raises_in_the_waiting_code():
    future = asyncio.get_running_loop().create_future()

    settle_delivery(future, "broker down")

    with pytest.raises(KafkaException):
        future.result()


async def test_a_late_answer_for_a_publisher_that_was_cancelled_is_ignored():
    future = asyncio.get_running_loop().create_future()
    future.cancel()  # the publisher stopped while it waited; Kafka answers later

    settle_delivery(future, None)  # must not raise InvalidStateError in the event loop

    assert future.cancelled()
