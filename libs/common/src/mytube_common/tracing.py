"""The trace context of an event: the W3C `traceparent`, as one string that can be stored and sent in a header."""

import re

from opentelemetry import context as otel_context
from opentelemetry.context import Context
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator

_PROPAGATOR = TraceContextTextMapPropagator()
_TRACEPARENT = re.compile(r"^00-(?!0{32})[0-9a-f]{32}-(?!0{16})[0-9a-f]{16}-[0-9a-f]{2}$")


def is_traceparent(value: str | None) -> bool:
    return value is not None and _TRACEPARENT.match(value) is not None


def current_traceparent() -> str | None:
    """The trace context of the span that is current now, if there is one."""
    carrier: dict[str, str] = {}
    _PROPAGATOR.inject(carrier, otel_context.get_current())
    return carrier.get("traceparent")


def context_of(traceparent: str | None) -> Context | None:
    """A context in which a new span is a child of the span `traceparent` names; None when there is no such span."""
    if not is_traceparent(traceparent):
        return None
    assert traceparent is not None
    return _PROPAGATOR.extract({"traceparent": traceparent})
