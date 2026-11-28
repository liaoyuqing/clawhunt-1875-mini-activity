"""Measure the latency of one panel request over the fictional data set.

Writes docs/checks/08-bench.log so the delivery text can quote a measured number
instead of a target.
"""
from __future__ import annotations

import os
import statistics
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from fastapi.testclient import TestClient  # noqa: E402

from app.cache import NullCache  # noqa: E402
from app.config import Principal, Settings  # noqa: E402
from app.db import make_engine, make_session_factory  # noqa: E402
from app.fixtures import ANCHOR, seed  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import Base  # noqa: E402


def main() -> None:
    url = os.environ.get("DASH_TEST_DATABASE_URL", "sqlite+pysqlite:///:memory:")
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
                        principals={"token-reader-0001": Principal("panel-reader", frozenset({"dash:read"}),
                                                              frozenset({"S-1001", "S-1003", "S-1004"}))})
    app = create_app(settings=settings, engine=engine)
    app.state.cache = NullCache()
    from app.clock import today as clock_today

    app.dependency_overrides[clock_today] = lambda: ANCHOR

    client = TestClient(app)
    client.headers.update({"Authorization": "Bearer token-reader-0001"})
    samples = []
    for _ in range(30):
        started = time.perf_counter()
        response = client.get("/api/dash/mini-activity", params={"site_id": "S-1001", "period": "30d"})
        samples.append((time.perf_counter() - started) * 1000)
        assert response.status_code == 200

    samples.sort()
    p50 = samples[len(samples) // 2]
    p95 = samples[int(len(samples) * 0.95) - 1]
    backend = "postgresql" if url.startswith("postgresql") else "sqlite"
    lines = [
        "backend=%s samples=%d" % (backend, len(samples)),
        "p50_ms=%.1f p95_ms=%.1f max_ms=%.1f min_ms=%.1f" % (p50, p95, samples[-1], samples[0]),
        "mean_ms=%.1f" % statistics.fmean(samples),
    ]
    suffix = "-pg" if backend == "postgresql" else ""
    path = os.path.join(ROOT, "docs", "checks", "08-bench%s.log" % suffix)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
