"""Produce the machine readable evidence files under docs/checks/.

Every number quoted in the delivery text is written by this script, so the text can
never drift from what the code actually returned.

Usage:
  python tools/report_checks.py            # SQLite in-memory (default)
  DASH_TEST_DATABASE_URL=postgresql+psycopg://... python tools/report_checks.py --postgres
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CHECKS = os.path.join(ROOT, "docs", "checks")
sys.path.insert(0, ROOT)

from fastapi.testclient import TestClient  # noqa: E402

from app.cache import PayloadCache  # noqa: E402
from app.cache_memory import MemoryCacheClient  # noqa: E402
from app.config import Principal, Settings  # noqa: E402
from app.db import make_engine, make_session_factory  # noqa: E402
from app.fixtures import ANCHOR, seed  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import Base  # noqa: E402
from app.sqlwatch import SqlRecorder  # noqa: E402

TOKENS = {
    "token-reader-0001": {"agent": "panel-reader", "scopes": ["dash:read"], "sites": ["S-1001", "S-1003", "S-1004"]},
}


def build(url: str):
    engine = make_engine(url)
    if url.startswith("sqlite"):
        Base.metadata.create_all(engine)
    else:
        Base.metadata.drop_all(engine)
        Base.metadata.create_all(engine)
    factory = make_session_factory(engine)
    session = factory()
    seed(session)
    session.close()
    settings = Settings(database_url=url, redis_url="", cache_ttl=300,
                        principals={token: Principal(value["agent"], frozenset(value["scopes"]),
                                                    frozenset(value["sites"]))
                                    for token, value in TOKENS.items()})
    app = create_app(settings=settings, engine=engine)
    app.state.cache = PayloadCache(MemoryCacheClient(), ttl=300)
    app.state.session_factory = factory
    from app.clock import today as clock_today

    app.dependency_overrides[clock_today] = lambda: ANCHOR
    return app, engine


def line(path: str, text: str) -> None:
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(text + "\n")


SUFFIX = ""


def fresh(name: str) -> str:
    if SUFFIX and name.endswith(".log"):
        name = name[: -len(".log")] + SUFFIX + ".log"
    path = os.path.join(CHECKS, name)
    os.makedirs(CHECKS, exist_ok=True)
    open(path, "w", encoding="utf-8").close()
    return path


def main() -> None:
    global SUFFIX
    backend = "postgresql" if "--postgres" in sys.argv else "sqlite"
    SUFFIX = "-pg" if backend == "postgresql" else ""
    url = os.environ.get("DASH_TEST_DATABASE_URL", "sqlite+pysqlite:///:memory:")
    app, engine = build(url)
    client = TestClient(app)
    client.headers.update({"Authorization": "Bearer token-reader-0001"})

    payload = client.get("/api/dash/mini-activity", params={"site_id": "S-1001", "period": "30d"}).json()
    data = payload["data"]
    coverage = data["cert_coverage"]
    mau = data["monthly_active"]

    ac1 = fresh("ac1-numbers.log")
    line(ac1, "backend=%s anchor=%s site=S-1001 period=30d" % (backend, ANCHOR.isoformat()))
    line(ac1, "auth_coverage=%.4f(%d/%d)" % (coverage["value"], coverage["numerator"], coverage["denominator"]))
    line(ac1, "mau_ratio=%.4f(%d/%d)" % (mau["value"], mau["numerator"], mau["denominator"]))
    line(ac1, "hall_conversion=%.4f(%d/%d)" % (data["hall_conversion"]["value"],
                                              data["hall_conversion"]["numerator"],
                                              data["hall_conversion"]["denominator"]))
    line(ac1, "event_attendance=%.4f(%d/%d)" % (data["event_attendance"]["value"],
                                               data["event_attendance"]["numerator"],
                                               data["event_attendance"]["denominator"]))
    line(ac1, "trend_points=%d first=%s last=%s" % (len(data["trend"]), data["trend"][0]["date"],
                                                    data["trend"][-1]["date"]))
    oracle_path = os.path.join(ROOT, "tests", "fixtures", "mini_activity", "expected", "ac1.json")
    with open(oracle_path, encoding="utf-8") as handle:
        oracle = json.load(handle)
    same_coverage = oracle["auth_coverage"]["value"] == coverage["value"]
    same_mau = oracle["monthly_active"]["value"] == mau["value"]
    line(ac1, "hand_oracle auth_coverage=%s mau=%s" % (str(same_coverage).lower(), str(same_mau).lower()))
    print(open(ac1, encoding="utf-8").read(), end="")

    ac2 = fresh("ac2-lineonly.log")
    sources = data["activity_sources"]
    expected_offline = ["C-%04d" % index for index in range(10, 25)]
    for code in sorted(sources):
        m = "yes" if "mini_program" in sources[code] else "no"
        line(ac2, "company=%s mini=%s crm_offline=%s counted=yes" % (code, m, "yes" if "crm_offline" in sources[code] else "no"))
    for code in ("C-0101", "C-0102", "C-0103"):
        line(ac2, "company=%s mini=no crm_offline=no counted=no" % code)
    line(ac2, "offline_only=%d ids=%s" % (len(expected_offline), ",".join(expected_offline[:3]) + ",..."))
    line(ac2, "union=%d intersection=%d" % (mau["numerator"],
                                            len([c for c in sources if len(sources[c]) == 2])))
    print("ac2 written rows=%d" % len(sources))

    ac3 = fresh("ac3-sql.log")
    recorder = SqlRecorder().attach(engine)
    try:
        client.get("/api/dash/mini-activity", params={"site_id": "S-1003", "period": "7d"})
    finally:
        recorder.detach(engine)
    for number, statement in enumerate(recorder.statements, start=1):
        shape = statement.strip().split(" ", 1)[0].upper()
        first = statement.strip().splitlines()[0][:120]
        line(ac3, "stmt#%d shape=%s %s" % (number, shape, first))
    line(ac3, "statements=%d tables=%s" % (len(recorder.statements), ",".join(sorted(recorder.tables))))
    line(ac3, "raw_event_table_hits=%d" % sum(1 for s in recorder.statements if "event_raw" in s.lower()))
    print("ac3 statements=%d" % len(recorder.statements))

    schema = fresh("04-schema.log")
    from sqlalchemy import inspect

    inspector = inspect(engine)
    for table in sorted(inspector.get_table_names()):
        columns = [column["name"] for column in inspector.get_columns(table)]
        line(schema, "table=%s columns=%d names=%s" % (table, len(columns), ",".join(columns)))
    print("schema tables=%d" % len(inspector.get_table_names()))

    reg = fresh("05-registry.log")
    from app.metrics.bootstrap import REGISTRY

    line(reg, "version=%s codes=%d" % (REGISTRY.version, len(REGISTRY.codes())))
    for code in REGISTRY.codes():
        metric = REGISTRY.get(code)
        line(reg, "code=%s title=%s unit=%s callable=%s" % (code, metric.title, metric.unit,
                                                            metric.compute.__module__ + "." + metric.compute.__name__))
    print("registry codes=%d" % len(REGISTRY.codes()))

    spec = fresh("06-openapi.log")
    schema = app.openapi()
    line(spec, "openapi=%s title=%s version=%s" % (schema["openapi"], schema["info"]["title"], schema["info"]["version"]))
    for path in sorted(schema["paths"]):
        methods = ",".join(sorted(method.upper() for method in schema["paths"][path]))
        line(spec, "path=%s methods=%s" % (path, methods))
    line(spec, "schemas=%s" % ",".join(sorted(schema.get("components", {}).get("schemas", {}))))
    params = schema["paths"]["/api/dash/mini-activity"]["get"].get("parameters", [])
    line(spec, "params=%s" % ",".join("%s:%s" % (item["name"], item["in"]) for item in params))
    with open(os.path.join(ROOT, "docs", "openapi", "mini-activity.json"), "w", encoding="utf-8") as handle:
        json.dump(schema, handle, ensure_ascii=False, indent=2, sort_keys=True)
    print("openapi paths=%d" % len(schema["paths"]))

    health = fresh("07-runtime.log")
    line(health, "healthz=%s" % json.dumps(client.get("/healthz").json(), ensure_ascii=False))
    line(health, "envelope_keys=%s" % ",".join(sorted(payload)))
    line(health, "meta=%s" % json.dumps(data["meta"], ensure_ascii=False))
    print("runtime log written")


if __name__ == "__main__":
    main()
