"""Export precomputed analytical snapshots for the live GitHub Pages BI dashboard."""

from __future__ import annotations

import json
from pathlib import Path

from .generator import build_warehouse
from .queries import AnalyticsRepository

BASE_DIR = Path(__file__).resolve().parents[2]


def export_dashboard(output_path: Path | None = None) -> Path:
    conn = build_warehouse(":memory:", seed=42, num_months=12)
    repo = AnalyticsRepository(conn)
    target = output_path or (BASE_DIR / "docs" / "data" / "dashboard.json")
    target.parent.mkdir(parents=True, exist_ok=True)

    payload = {
        "kpis": repo.kpi_summary(),
        "mrr_waterfall": repo.mrr_waterfall(),
        "cohorts": repo.cohort_retention(),
        "funnel": repo.funnel_conversion(),
        "segments": {
            "channel": repo.churn_by_segment("channel"),
            "region": repo.churn_by_segment("region"),
            "segment": repo.churn_by_segment("segment"),
            "initial_plan": repo.churn_by_segment("initial_plan"),
        },
        "anomalies": repo.detect_churn_anomalies(),
    }
    target.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return target


if __name__ == "__main__":
    out = export_dashboard()
    print(f"Exported dashboard data to {out}")
