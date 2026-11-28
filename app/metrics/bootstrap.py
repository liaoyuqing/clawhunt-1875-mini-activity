"""Register the six panel metrics into the code registry."""
from __future__ import annotations

from app.metrics import calc
from app.metrics.registry import DEFAULT_REGISTRY, Metric, MetricRegistry

CODES = {
    "MC-001": ("认证覆盖率", "ratio"),
    "MC-002": ("月活跃会员企业占比", "ratio"),
    "MC-003": ("日活与月活趋势", "series"),
    "MC-004": ("资源大厅转化率", "ratio"),
    "MC-005": ("活动报名到场率", "ratio"),
    "MC-006": ("访问量前 10 页面", "list"),
}


def build_registry() -> MetricRegistry:
    registry = DEFAULT_REGISTRY
    registry.register("MC-001", *CODES["MC-001"], calc.cert_coverage)
    registry.register("MC-002", *CODES["MC-002"], calc.monthly_active)
    registry.register("MC-003", *CODES["MC-003"], calc.trend)
    registry.register("MC-004", *CODES["MC-004"], calc.hall_conversion)
    registry.register("MC-005", *CODES["MC-005"], calc.event_attendance)
    registry.register("MC-006", *CODES["MC-006"], calc.top_pages)
    return registry


REGISTRY: MetricRegistry = build_registry()
