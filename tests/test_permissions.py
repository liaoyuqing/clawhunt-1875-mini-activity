"""Scope and site visibility: an unauthorised call fails loudly, never silently empty."""
from __future__ import annotations

from fastapi.testclient import TestClient

PARAMS = {"site_id": "S-1001", "period": "30d"}


def test_missing_token_is_rejected(client):
    response = client.get("/api/dash/mini-activity", params=PARAMS)
    assert response.status_code == 401
    assert response.json()["code"] == 40301


def test_unknown_token_is_rejected(client):
    response = client.get("/api/dash/mini-activity", params=PARAMS,
                          headers={"Authorization": "Bearer not-a-token-0001"})
    assert response.status_code == 401
    assert response.json()["code"] == 40301


def test_missing_scope_is_forbidden(app):
    with TestClient(app) as scoped:
        scoped.headers.update({"Authorization": "Bearer token-noscope-0001"})
        response = scoped.get("/api/dash/mini-activity", params=PARAMS)
    assert response.status_code == 403
    assert response.json()["code"] == 40302
    assert response.json()["data"] is None


def test_site_outside_the_scope_is_forbidden(reader):
    """S-1002 exists in the data but is not visible to this caller."""
    response = reader.get("/api/dash/mini-activity", params={"site_id": "S-1002", "period": "30d"})
    assert response.status_code == 403
    assert response.json()["code"] == 40303
    assert "S-1002" in response.json()["message"]


def test_forbidden_site_does_not_leak_an_empty_payload(reader):
    response = reader.get("/api/dash/mini-activity", params={"site_id": "S-1002", "period": "30d"})
    assert response.status_code != 200
    assert response.json()["data"] is None


def test_empty_site_parameter_is_forbidden(reader):
    response = reader.get("/api/dash/mini-activity", params={"site_id": "", "period": "30d"})
    assert response.status_code == 403
