"""Deterministic synthetic B2B SaaS analytical warehouse generator (SQLite)."""

from __future__ import annotations

import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

PLANS = {
    "Starter": {"price": 49, "weight": 0.50, "churn_prob": 0.068},
    "Growth": {"price": 149, "weight": 0.34, "churn_prob": 0.041},
    "Enterprise": {"price": 499, "weight": 0.16, "churn_prob": 0.019},
}
CHANNELS = ["Organic SEO", "Product-Led", "Paid Search", "Outbound Sales", "Partner"]
REGIONS = ["India", "North America", "Europe", "APAC"]
SEGMENTS = ["SMB", "Mid-Market", "Enterprise"]

FUNNEL_STAGES = [
    ("signup", 1.00),
    ("onboarding_complete", 0.78),
    ("first_value_action", 0.59),
    ("team_invited", 0.36),
    ("paid_conversion", 0.24),
]

SCHEMA_SQL = """
DROP TABLE IF EXISTS funnel_events;
DROP TABLE IF EXISTS monthly_subscriptions;
DROP TABLE IF EXISTS customers;

CREATE TABLE customers (
    customer_id INTEGER PRIMARY KEY,
    signup_date TEXT NOT NULL,
    signup_month TEXT NOT NULL,
    channel TEXT NOT NULL,
    region TEXT NOT NULL,
    segment TEXT NOT NULL,
    initial_plan TEXT NOT NULL,
    converted_to_paid INTEGER NOT NULL CHECK (converted_to_paid IN (0, 1))
);

CREATE TABLE monthly_subscriptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id INTEGER NOT NULL,
    month TEXT NOT NULL,
    plan TEXT NOT NULL,
    mrr REAL NOT NULL CHECK (mrr >= 0),
    status TEXT NOT NULL CHECK (status IN ('new', 'active', 'expansion', 'contraction', 'churned')),
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
);

CREATE TABLE funnel_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id INTEGER NOT NULL,
    stage TEXT NOT NULL,
    stage_order INTEGER NOT NULL,
    event_date TEXT NOT NULL,
    channel TEXT NOT NULL,
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
);

CREATE INDEX idx_subs_month ON monthly_subscriptions(month);
CREATE INDEX idx_subs_customer ON monthly_subscriptions(customer_id);
CREATE INDEX idx_customers_cohort ON customers(signup_month);
CREATE INDEX idx_funnel_stage ON funnel_events(stage_order);
"""


def _months_range(start_year: int = 2025, start_month: int = 1, count: int = 12) -> list[str]:
    result: list[str] = []
    y, m = start_year, start_month
    for _ in range(count):
        result.append(f"{y:04d}-{m:02d}")
        m += 1
        if m > 12:
            m = 1
            y += 1
    return result


def build_warehouse(db_path: str | Path = ":memory:", seed: int = 42, num_months: int = 12) -> sqlite3.Connection:
    """Create and populate a deterministic B2B SaaS analytics database."""
    rng = random.Random(seed)
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA_SQL)

    months = _months_range(2025, 1, num_months)
    plan_names = list(PLANS.keys())
    plan_weights = [PLANS[p]["weight"] for p in plan_names]
    channel_weights = [0.28, 0.27, 0.20, 0.15, 0.10]
    region_weights = [0.34, 0.30, 0.22, 0.14]

    customer_id = 0
    customers_rows = []
    subs_rows = []
    funnel_rows = []

    for m_idx, month in enumerate(months):
        year, mon = map(int, month.split("-"))
        # Realistic startup growth curve across cohorts
        signups_this_month = 95 + m_idx * 14 + rng.randint(-8, 12)
        for _ in range(signups_this_month):
            customer_id += 1
            day = rng.randint(1, 27)
            s_date = date(year, mon, day)
            channel = rng.choices(CHANNELS, weights=channel_weights, k=1)[0]
            region = rng.choices(REGIONS, weights=region_weights, k=1)[0]
            plan = rng.choices(plan_names, weights=plan_weights, k=1)[0]
            segment = "Enterprise" if plan == "Enterprise" else ("Mid-Market" if plan == "Growth" else "SMB")

            # Funnel progression with channel conversion nuance
            channel_boost = {"Product-Led": 1.18, "Partner": 1.12, "Organic SEO": 1.04, "Outbound Sales": 0.96, "Paid Search": 0.84}[channel]
            reached_stage = 0
            for order, (stage, base_rate) in enumerate(FUNNEL_STAGES, start=1):
                if order == 1:
                    reached_stage = 1
                else:
                    prev_rate = FUNNEL_STAGES[order - 2][1]
                    step_prob = min(0.95, (base_rate / prev_rate) * (channel_boost if order >= 4 else 1.0))
                    if rng.random() <= step_prob:
                        reached_stage = order
                    else:
                        break
                ev_date = s_date + timedelta(days=(order - 1) * rng.randint(1, 3))
                funnel_rows.append((customer_id, stage, order, ev_date.isoformat(), channel))

            converted = 1 if reached_stage == len(FUNNEL_STAGES) else 0
            customers_rows.append((customer_id, s_date.isoformat(), month, channel, region, segment, plan, converted))

            if not converted:
                continue

            current_plan = plan
            current_mrr = float(PLANS[current_plan]["price"])
            alive = True
            for follow_idx in range(m_idx, num_months):
                follow_month = months[follow_idx]
                if not alive:
                    break
                if follow_idx == m_idx:
                    subs_rows.append((customer_id, follow_month, current_plan, current_mrr, "new"))
                    continue

                # Inject realistic churn spike in August 2025 for anomaly detection showcase
                churn_multiplier = 2.3 if follow_month == "2025-08" else 1.0
                churn_p = PLANS[current_plan]["churn_prob"] * churn_multiplier
                if channel == "Paid Search":
                    churn_p *= 1.35
                elif channel == "Product-Led":
                    churn_p *= 0.82

                roll = rng.random()
                if roll < churn_p:
                    subs_rows.append((customer_id, follow_month, current_plan, 0.0, "churned"))
                    alive = False
                elif roll < churn_p + 0.055 and current_plan != "Enterprise":
                    next_plan = "Growth" if current_plan == "Starter" else "Enterprise"
                    current_plan = next_plan
                    current_mrr = float(PLANS[current_plan]["price"])
                    subs_rows.append((customer_id, follow_month, current_plan, current_mrr, "expansion"))
                elif roll < churn_p + 0.072 and current_plan != "Starter":
                    prev_plan = "Starter" if current_plan == "Growth" else "Growth"
                    current_plan = prev_plan
                    current_mrr = float(PLANS[current_plan]["price"])
                    subs_rows.append((customer_id, follow_month, current_plan, current_mrr, "contraction"))
                else:
                    subs_rows.append((customer_id, follow_month, current_plan, current_mrr, "active"))

    conn.executemany(
        """
        INSERT INTO customers (customer_id, signup_date, signup_month, channel, region, segment, initial_plan, converted_to_paid)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        customers_rows,
    )
    conn.executemany(
        """
        INSERT INTO monthly_subscriptions (customer_id, month, plan, mrr, status)
        VALUES (?, ?, ?, ?, ?)
        """,
        subs_rows,
    )
    conn.executemany(
        """
        INSERT INTO funnel_events (customer_id, stage, stage_order, event_date, channel)
        VALUES (?, ?, ?, ?, ?)
        """,
        funnel_rows,
    )
    conn.commit()
    return conn
