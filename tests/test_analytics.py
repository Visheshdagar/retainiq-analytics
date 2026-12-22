from fastapi.testclient import TestClient

from retainiq.api import app
from retainiq.generator import build_warehouse
from retainiq.queries import AnalyticsRepository

client = TestClient(app)


def test_warehouse_and_kpi_invariants() -> None:
    conn = build_warehouse(":memory:", seed=42, num_months=12)
    repo = AnalyticsRepository(conn)
    kpis = repo.kpi_summary()
    assert kpis["mrr"] > 0
    assert kpis["arr"] == round(kpis["mrr"] * 12, 2)
    assert kpis["active_customers"] > 0
    assert 0 < kpis["paid_conversion_pct"] < 100


def test_cohort_month_zero_is_100_percent() -> None:
    conn = build_warehouse(":memory:", seed=42, num_months=12)
    repo = AnalyticsRepository(conn)
    month_zero = [c for c in repo.cohort_retention() if c["month_offset"] == 0]
    assert len(month_zero) == 12
    assert all(c["retention_pct"] == 100.0 for c in month_zero)


def test_funnel_strictly_non_increasing() -> None:
    conn = build_warehouse(":memory:", seed=42, num_months=12)
    repo = AnalyticsRepository(conn)
    stages = repo.funnel_conversion()
    assert len(stages) == 5
    users = [s["users"] for s in stages]
    assert users == sorted(users, reverse=True)


def test_detects_seeded_churn_spike() -> None:
    conn = build_warehouse(":memory:", seed=42, num_months=12)
    repo = AnalyticsRepository(conn)
    anomalies = repo.detect_churn_anomalies(z_threshold=1.5)
    assert any(a["month"] == "2025-08" and a["direction"] == "spike" for a in anomalies)


def test_api_endpoints() -> None:
    assert client.get("/health").status_code == 200
    assert client.get("/kpis").status_code == 200
    assert client.get("/mrr-trend").status_code == 200
    assert client.get("/cohorts").status_code == 200
    assert client.get("/funnel").status_code == 200
    assert client.get("/anomalies").status_code == 200
    assert client.get("/churn-segments?dimension=channel").status_code == 200
    assert client.get("/churn-segments?dimension=invalid").status_code == 400
