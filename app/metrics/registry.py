"""The metric code registry.

Every block of the panel is addressed by a stable code. The version string is part
of the cache key, so publishing a new version of any calculation invalidates the
cached payload without touching Redis by hand.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

REGISTRY_VERSION = "2026.11.1"


@dataclass(frozen=True)
class Metric:
    code: str
    title: str
    unit: str
    compute: Callable[..., Any]


class MetricRegistry:
    def __init__(self, version: str = REGISTRY_VERSION) -> None:
        self._metrics: dict[str, Metric] = {}
        self._version = version

    @property
    def version(self) -> str:
        return self._version

    def register(self, code: str, title: str, unit: str, func: Callable[..., Any]) -> Metric:
        metric = Metric(code=code, title=title, unit=unit, compute=func)
        self._metrics[code] = metric
        return metric

    def get(self, code: str) -> Metric:
        if code not in self._metrics:
            raise KeyError("metric %s is not registered" % code)
        return self._metrics[code]

    def codes(self) -> list[str]:
        return sorted(self._metrics)

    def bump(self, version: str) -> None:
        self._version = version

    def compute(self, code: str, **kwargs: Any) -> Any:
        return self.get(code).compute(**kwargs)


DEFAULT_REGISTRY = MetricRegistry()
