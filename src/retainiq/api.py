"""FastAPI service exposing RetainIQ SQL analytics endpoints."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from .generator import build_warehouse
from .queries import AnalyticsRepository

app = FastAPI(
    title="RetainIQ Analytics API",
    version="1.0.0",
    description="SQL-first SaaS cohort retention, MRR waterfall, funnel conversion, and churn anomaly API.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

_conn = build_warehouse(":memory:", seed=42, num_months=12)
repo = AnalyticsRepository(_conn)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "warehouse": "sqlite-in-memory"}


@app.get("/kpis")
def kpis() -> dict[str, object]:
    return repo.kpi_summary()


@app.get("/mrr-trend")
def mrr_trend() -> dict[str, object]:
    return {"months": repo.mrr_waterfall()}


@app.get("/cohorts")
def cohorts() -> dict[str, object]:
    return {"cells": repo.cohort_retention()}


@app.get("/churn-segments")
def churn_segments(dimension: str = Query(default="channel")) -> dict[str, object]:
    try:
        rows = repo.churn_by_segment(dimension)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"dimension": dimension, "segments": rows}


@app.get("/funnel")
def funnel() -> dict[str, object]:
    return {"stages": repo.funnel_conversion()}


@app.get("/anomalies")
def anomalies(z_threshold: float = Query(default=1.6, ge=0.5, le=4.0)) -> dict[str, object]:
    return {"z_threshold": z_threshold, "anomalies": repo.detect_churn_anomalies(z_threshold=z_threshold)}
