"""The committed OpenAPI fragment describes the endpoint that actually exists."""
from __future__ import annotations

import os

import yaml


def test_fragment_documents_the_delivered_route():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(root, "docs", "openapi", "mini-activity.yaml")
    with open(path, encoding="utf-8") as handle:
        spec = yaml.safe_load(handle)
    assert "/api/dash/mini-activity" in spec["paths"]
    operation = spec["paths"]["/api/dash/mini-activity"]["get"]
    names = {item["name"] for item in operation["parameters"]}
    assert {"site_id", "period", "Authorization"} <= names


def test_fragment_declares_all_error_statuses_and_the_six_blocks():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(root, "docs", "openapi", "mini-activity.yaml")
    with open(path, encoding="utf-8") as handle:
        spec = yaml.safe_load(handle)
    responses = spec["paths"]["/api/dash/mini-activity"]["get"]["responses"]
    assert {"200", "401", "403", "422"} == set(responses)
    panel = spec["components"]["schemas"]["Panel"]["properties"]
    for block in ("cert_coverage", "monthly_active", "trend", "hall_conversion", "event_attendance", "top_pages"):
        assert block in panel
    assert spec["components"]["schemas"]["Envelope"]["required"] == ["code", "message", "data", "request_id"]


def test_period_enum_matches_the_implementation():
    from app.metrics.period import PERIOD_DAYS

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, "docs", "openapi", "mini-activity.yaml"), encoding="utf-8") as handle:
        spec = yaml.safe_load(handle)
    period = [item for item in spec["paths"]["/api/dash/mini-activity"]["get"]["parameters"]
              if item["name"] == "period"][0]
    assert set(period["schema"]["enum"]) == set(PERIOD_DAYS)
    assert period["schema"]["default"] == "30d"
