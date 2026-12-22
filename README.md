# RetainIQ Analytics

![CI](https://github.com/Visheshdagar/retainiq-analytics/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![SQL](https://img.shields.io/badge/SQL-CTEs%20%26%20Window%20Functions-4479A1?logo=sqlite&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-blue.svg)

**SQL-first B2B SaaS Revenue, Cohort Retention, Funnel & Churn Analytics Engine** pairing production-style analytical SQL (CTEs, window functions, cohort indexing) with a FastAPI analytics service, automated data-quality tests, and an interactive browser BI dashboard.

> **[Explore the Live BI Dashboard →](https://visheshdagar.github.io/retainiq-analytics/)**

## Snapshot Metrics (Deterministic `seed=42`, 12 Months)

| Metric | Value |
| --- | ---: |
| Ending MRR (2025-12) | $83,164 (+12.21% MoM) |
| Annualized ARR | $997,968 |
| Avg Net Revenue Retention (NRR) | 100.13% |
| Active Paid Customers | 436 |
| ARPU | $190.74 |
| Total Signups / Paid Conversion | 2,089 / 25.9% |
| Flagged Churn Anomaly | 2025-08 spike (11.76% vs 4.46% baseline, z = +2.47) |

## Architecture

```mermaid
flowchart LR
    G["Deterministic SaaS Generator<br/>(seed=42, 3 normalized tables)"] --> DB["SQLite Analytical Warehouse<br/>(customers, monthly_subscriptions, funnel_events)"]
    DB --> SQL["SQL Analytics Layer<br/>(CTEs, LAG, cohort offset, funnel)"]
    SQL --> API["FastAPI REST API<br/>(/kpis, /mrr-trend, /cohorts, /funnel, /anomalies)"]
    SQL --> EXP["Dashboard Snapshot Exporter<br/>(docs/data/dashboard.json)"]
    EXP --> UI["Interactive BI Dashboard<br/>(GitHub Pages + Chart.js)"]
```

## Key Features

- **Real SQL Analytics (`sql/analytics_queries.sql`):**
  - **MRR Waterfall & NRR** using `LAG(mrr) OVER (PARTITION BY customer_id ORDER BY month)` to classify New, Expansion, Contraction, and Churned MRR.
  - **Cohort Retention Matrix (M0–M11)** computing integer month offsets against each paid customer's signup cohort.
  - **Onboarding-to-Paid Funnel** with step-by-step and overall conversion attribution.
  - **Segment Churn & LTV** across Acquisition Channel, Initial Plan, Region, and Customer Segment.
- **Automated Churn Anomaly Detection:** Flags unexpected retention spikes/drops using Z-score thresholding across monthly logo churn rates.
- **Automated Data-Quality Tests:** `pytest` validates KPI invariants (`ARR = 12 * MRR`), cohort M0 = 100%, funnel monotonicity, seeded anomaly detection, and HTTP API contracts.

## Quickstart

```bash
git clone https://github.com/Visheshdagar/retainiq-analytics.git
cd retainiq-analytics
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# Run analytics & API invariant tests
PYTHONPATH=src pytest -v

# Regenerate static dashboard JSON
PYTHONPATH=src python -m retainiq.export_dashboard

# Start FastAPI server (Swagger UI at http://127.0.0.1:8000/docs)
PYTHONPATH=src uvicorn retainiq.api:app --reload
```

### Docker

```bash
docker build -t retainiq-analytics .
docker run -p 8000:8000 retainiq-analytics
```

## API Endpoints

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/health` | Warehouse health check |
| `GET` | `/kpis` | Executive KPI summary (MRR, ARR, NRR, ARPU, conversion) |
| `GET` | `/mrr-trend` | Monthly MRR waterfall components & logo churn |
| `GET` | `/cohorts` | Cohort retention matrix cells (M0–M11) |
| `GET` | `/churn-segments?dimension=channel` | Churn & LTV grouped by `channel`, `region`, `segment`, or `initial_plan` |
| `GET` | `/funnel` | Onboarding-to-paid funnel step & overall conversion |
| `GET` | `/anomalies?z_threshold=1.6` | Statistical Z-score churn anomaly detection |

## Author

**Vishesh Dagar** · [Portfolio](https://visheshdagar.github.io) · [GitHub](https://github.com/Visheshdagar) · [LinkedIn](https://www.linkedin.com/in/vishesh-dagar-76a21b374)
