from typing import Any

from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader


def meters() -> tuple[MeterProvider, InMemoryMetricReader]:
    """A meter provider that keeps what it measures in memory, and the reader to ask it."""
    reader = InMemoryMetricReader()
    return MeterProvider(metric_readers=[reader]), reader


def points(reader: InMemoryMetricReader, name: str) -> list[tuple[dict[str, Any], Any]]:
    """The data points of a metric: the attributes of each and its value (the sum, or the count of a histogram)."""
    found = []
    data = reader.get_metrics_data()
    for resource in data.resource_metrics if data else []:
        for scope in resource.scope_metrics:
            for metric in scope.metrics:
                if metric.name == name:
                    for point in metric.data.data_points:
                        value = point.count if hasattr(point, "count") else point.value
                        found.append((dict(point.attributes or {}), value))
    return found
