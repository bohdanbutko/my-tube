class OutboxEvents[Event]:
    """Collects the events of a unit of work; the unit of work writes them to the outbox on commit."""

    def __init__(self) -> None:
        self.collected: list[Event] = []

    def add(self, event: Event) -> None:
        self.collected.append(event)
