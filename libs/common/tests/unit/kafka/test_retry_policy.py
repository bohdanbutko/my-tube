import pytest

from mytube_common.kafka import RetryPolicy


def test_the_default_policy_is_a_valid_one():
    assert RetryPolicy().max_attempts == 3


@pytest.mark.parametrize(
    ("max_attempts", "delay"),
    [(0, 1.0), (3, -1.0), (5, 30.0), (10, 1.0)],
    ids=["no-attempts", "negative-delay", "pauses-too-long-in-all", "too-many-doublings"],
)
def test_a_policy_that_cannot_work_is_refused_when_it_is_made(max_attempts: int, delay: float):
    """The consumer sleeps between the attempts without polling: pauses that add up to more than the broker allows
    between two polls (`max.poll.interval.ms`, five minutes) get it thrown out of its group."""
    with pytest.raises(ValueError, match="RetryPolicy"):
        RetryPolicy(max_attempts=max_attempts, delay=delay)


def test_the_pauses_of_a_policy_add_up_to_a_time_the_broker_allows():
    assert RetryPolicy(max_attempts=5, delay=5.0).total_pause == 5 + 10 + 20 + 40
