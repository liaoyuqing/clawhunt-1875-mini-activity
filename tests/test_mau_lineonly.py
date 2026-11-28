"""MC-002 acceptance: offline-only companies count, silent companies do not."""
from __future__ import annotations

# The three companies whose only evidence is a CRM visit inside the last 30 days.
OFFLINE_ONLY = ["C-0010", "C-0012", "C-0015"]
# Every company that is active offline and has no mini-program activity at all.
OFFLINE_ONLY_ALL = ["C-%04d" % index for index in range(10, 25)]
SILENT = ["C-0101", "C-0102", "C-0103", "C-0104"]


def test_monthly_active_matches_hand_calculation(reader, expected):
    payload = reader.get("/api/dash/mini-activity", params={"site_id": "S-1001", "period": "30d"}).json()
    block = payload["data"]["monthly_active"]
    oracle = expected["ac1"]["monthly_active"]
    assert block["numerator"] == oracle["numerator"] == 77
    assert block["denominator"] == oracle["denominator"] == 120
    assert block["value"] == oracle["value"] == 0.6417
    assert block["members"] == oracle["members"]


def test_offline_only_companies_are_counted(reader):
    """These three have zero mini-program events and only CRM visits."""
    payload = reader.get("/api/dash/mini-activity", params={"site_id": "S-1001", "period": "30d"}).json()
    members = payload["data"]["monthly_active"]["members"]
    sources = payload["data"]["activity_sources"]
    for code in OFFLINE_ONLY:
        assert code in members, code
        assert sources[code] == ["crm_offline"], code


def test_companies_without_any_interaction_are_excluded(reader):
    payload = reader.get("/api/dash/mini-activity", params={"site_id": "S-1001", "period": "30d"}).json()
    members = payload["data"]["monthly_active"]["members"]
    for code in SILENT:
        assert code not in members, code


def test_both_sources_reported_once_with_two_evidence_entries(reader):
    payload = reader.get("/api/dash/mini-activity", params={"site_id": "S-1001", "period": "30d"}).json()
    sources = payload["data"]["activity_sources"]
    assert sources["C-0001"] == ["mini_program", "crm_offline"]
    assert len(payload["data"]["monthly_active"]["members"]) == len(set(sources)) == 77


def test_union_beats_intersection_control(reader, expected):
    """Reverse control: a join-only implementation would answer 9, not 77."""
    payload = reader.get("/api/dash/mini-activity", params={"site_id": "S-1001", "period": "30d"}).json()
    sources = payload["data"]["activity_sources"]
    intersection = [code for code, kinds in sources.items() if len(kinds) == 2]
    assert len(intersection) == 9
    assert payload["data"]["monthly_active"]["numerator"] == 77 != len(intersection)
    split = expected["ac2"]
    assert split["both"] == sorted(intersection)
    assert split["offline_only"] == OFFLINE_ONLY_ALL


def test_period_window_shifts_the_numerator(reader, expected):
    """7d narrows the numerator to 74, 30d answers 77, 90d widens it to 100."""
    seven = reader.get("/api/dash/mini-activity", params={"site_id": "S-1001", "period": "7d"}).json()
    ninety = reader.get("/api/dash/mini-activity", params={"site_id": "S-1001", "period": "90d"}).json()
    assert seven["data"]["monthly_active"]["numerator"] == 74
    assert seven["data"]["monthly_active"]["value"] == 0.6167
    assert ninety["data"]["monthly_active"]["numerator"] == 100
    assert ninety["data"]["monthly_active"]["denominator"] == 120
    assert ninety["data"]["monthly_active"]["value"] == 0.8333


def test_soft_deleted_companies_never_enter_the_denominator(reader):
    payload = reader.get("/api/dash/mini-activity", params={"site_id": "S-1001", "period": "90d"}).json()
    members = payload["data"]["monthly_active"]["members"]
    for code in ("C-0121", "C-0122", "C-0123", "C-0124", "C-0125", "C-0126"):
        assert code not in members, code
    assert payload["data"]["monthly_active"]["denominator"] == 120
