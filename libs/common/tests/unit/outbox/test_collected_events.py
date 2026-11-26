from mytube_common.outbox import OutboxEvents


def test_a_unit_of_work_collects_its_events_in_order():
    events = OutboxEvents[str]()

    events.add("first")
    events.add("second")

    assert events.collected == ["first", "second"]
