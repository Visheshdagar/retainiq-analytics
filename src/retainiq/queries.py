"""SQL-first analytical query layer using CTEs and window functions."""

from __future__ import annotations

import math
import sqlite3
from typing import Any


class AnalyticsRepository:
    """Executes analytical SQL queries against the RetainIQ SQLite warehouse."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def _fetchall_dict(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        cur = self.conn.execute(sql, params)
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]

    def mrr_waterfall(self) -> list[dict[str, Any]]:
        sql = """
        WITH lagged AS (
            SELECT
                customer_id,
                month,
                mrr,
                status,
                LAG(mrr, 1, 0.0) OVER (PARTITION BY customer_id ORDER BY month) AS prev_mrr
            FROM monthly_subscriptions
        ),
        monthly AS (
            SELECT
                month,
                ROUND(SUM(mrr), 2) AS ending_mrr,
                ROUND(SUM(CASE WHEN status = 'new' THEN mrr ELSE 0 END), 2) AS new_mrr,
                ROUND(SUM(CASE WHEN status = 'expansion' AND mrr > prev_mrr THEN mrr - prev_mrr ELSE 0 END), 2) AS expansion_mrr,
                ROUND(SUM(CASE WHEN status = 'contraction' AND prev_mrr > mrr THEN prev_mrr - mrr ELSE 0 END), 2) AS contraction_mrr,
                ROUND(SUM(CASE WHEN status = 'churned' THEN prev_mrr ELSE 0 END), 2) AS churned_mrr,
                COUNT(DISTINCT CASE WHEN mrr > 0 THEN customer_id END) AS active_customers,
                COUNT(DISTINCT CASE WHEN status = 'churned' THEN customer_id END) AS churned_customers
            FROM lagged
            GROUP BY month
        )
        SELECT
            month,
            ending_mrr,
            ROUND(ending_mrr * 12, 2) AS arr,
            new_mrr,
            expansion_mrr,
            contraction_mrr,
            churned_mrr,
            active_customers,
            churned_customers,
            ROUND(
                CASE
                    WHEN LAG(ending_mrr) OVER (ORDER BY month) > 0
                    THEN ((LAG(ending_mrr) OVER (ORDER BY month) + expansion_mrr - contraction_mrr - churned_mrr) * 100.0)
                         / LAG(ending_mrr) OVER (ORDER BY month)
                    ELSE 100.0
                END,
                2
            ) AS nrr_pct,
            ROUND(
                CASE
                    WHEN LAG(active_customers) OVER (ORDER BY month) > 0
                    THEN churned_customers * 100.0 / LAG(active_customers) OVER (ORDER BY month)
                    ELSE 0.0
                END,
                2
            ) AS logo_churn_pct
        FROM monthly
        ORDER BY month
        """
        return self._fetchall_dict(sql)

    def cohort_retention(self) -> list[dict[str, Any]]:
        sql = """
        WITH paid_cohorts AS (
            SELECT
                c.customer_id,
                c.signup_month AS cohort_month,
                (CAST(SUBSTR(c.signup_month, 1, 4) AS INTEGER) * 12 + CAST(SUBSTR(c.signup_month, 6, 2) AS INTEGER)) AS cohort_idx
            FROM customers c
            WHERE c.converted_to_paid = 1
        ),
        cohort_sizes AS (
            SELECT cohort_month, COUNT(*) AS cohort_size
            FROM paid_cohorts
            GROUP BY cohort_month
        ),
        activity AS (
            SELECT
                pc.cohort_month,
                ((CAST(SUBSTR(ms.month, 1, 4) AS INTEGER) * 12 + CAST(SUBSTR(ms.month, 6, 2) AS INTEGER)) - pc.cohort_idx) AS month_offset,
                COUNT(DISTINCT ms.customer_id) AS retained_customers
            FROM paid_cohorts pc
            JOIN monthly_subscriptions ms
              ON ms.customer_id = pc.customer_id AND ms.mrr > 0
            GROUP BY pc.cohort_month, month_offset
        )
        SELECT
            a.cohort_month,
            cs.cohort_size,
            a.month_offset,
            a.retained_customers,
            ROUND(a.retained_customers * 100.0 / cs.cohort_size, 1) AS retention_pct
        FROM activity a
        JOIN cohort_sizes cs ON cs.cohort_month = a.cohort_month
        WHERE a.month_offset >= 0
        ORDER BY a.cohort_month, a.month_offset
        """
        return self._fetchall_dict(sql)

    def churn_by_segment(self, dimension: str = "channel") -> list[dict[str, Any]]:
        allowed = {"channel", "region", "segment", "initial_plan"}
        if dimension not in allowed:
            raise ValueError(f"dimension must be one of {sorted(allowed)}")
        sql = f"""
        WITH customer_outcomes AS (
            SELECT
                c.customer_id,
                c.{dimension} AS group_name,
                MAX(CASE WHEN ms.status = 'churned' THEN 1 ELSE 0 END) AS ever_churned,
                SUM(ms.mrr) AS realized_revenue
            FROM customers c
            JOIN monthly_subscriptions ms ON ms.customer_id = c.customer_id
            WHERE c.converted_to_paid = 1
            GROUP BY c.customer_id, c.{dimension}
        )
        SELECT
            group_name,
            COUNT(*) AS paid_customers,
            SUM(ever_churned) AS churned_customers,
            ROUND(SUM(ever_churned) * 100.0 / COUNT(*), 2) AS churn_rate_pct,
            ROUND(AVG(realized_revenue), 2) AS avg_ltv_observed,
            ROUND(SUM(realized_revenue), 2) AS total_revenue
        FROM customer_outcomes
        GROUP BY group_name
        ORDER BY churn_rate_pct DESC
        """
        return self._fetchall_dict(sql)

    def funnel_conversion(self) -> list[dict[str, Any]]:
        sql = """
        WITH stage_counts AS (
            SELECT stage_order, stage, COUNT(DISTINCT customer_id) AS users
            FROM funnel_events
            GROUP BY stage_order, stage
        ),
        totals AS (
            SELECT users AS top_users FROM stage_counts WHERE stage_order = 1
        )
        SELECT
            sc.stage_order,
            sc.stage,
            sc.users,
            ROUND(sc.users * 100.0 / t.top_users, 2) AS overall_conv_pct,
            ROUND(
                CASE
                    WHEN LAG(sc.users) OVER (ORDER BY sc.stage_order) > 0
                    THEN sc.users * 100.0 / LAG(sc.users) OVER (ORDER BY sc.stage_order)
                    ELSE 100.0
                END,
                2
            ) AS step_conv_pct
        FROM stage_counts sc
        CROSS JOIN totals t
        ORDER BY sc.stage_order
        """
        return self._fetchall_dict(sql)

    def detect_churn_anomalies(self, z_threshold: float = 1.6) -> list[dict[str, Any]]:
        series = [row for row in self.mrr_waterfall() if row["logo_churn_pct"] > 0]
        if len(series) < 3:
            return []
        values = [float(r["logo_churn_pct"]) for r in series]
        mean = sum(values) / len(values)
        variance = sum((v - mean) ** 2 for v in values) / len(values)
        std = math.sqrt(variance) or 1e-9

        anomalies: list[dict[str, Any]] = []
        for row in series:
            z = (float(row["logo_churn_pct"]) - mean) / std
            if abs(z) >= z_threshold:
                anomalies.append(
                    {
                        "month": row["month"],
                        "logo_churn_pct": row["logo_churn_pct"],
                        "baseline_mean_pct": round(mean, 2),
                        "z_score": round(z, 2),
                        "direction": "spike" if z > 0 else "drop",
                    }
                )
        return anomalies

    def kpi_summary(self) -> dict[str, Any]:
        waterfall = self.mrr_waterfall()
        latest = waterfall[-1]
        prev = waterfall[-2] if len(waterfall) >= 2 else latest
        mrr_growth_pct = (
            round((latest["ending_mrr"] - prev["ending_mrr"]) * 100.0 / prev["ending_mrr"], 2)
            if prev["ending_mrr"] > 0
            else 0.0
        )
        total_signups = self.conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
        paid_signups = self.conn.execute("SELECT COUNT(*) FROM customers WHERE converted_to_paid = 1").fetchone()[0]
        arpu = round(latest["ending_mrr"] / latest["active_customers"], 2) if latest["active_customers"] else 0.0
        nrr_vals = [r["nrr_pct"] for r in waterfall[1:]]
        avg_nrr = round(sum(nrr_vals) / len(nrr_vals), 2) if nrr_vals else 100.0
        return {
            "latest_month": latest["month"],
            "mrr": latest["ending_mrr"],
            "arr": latest["arr"],
            "mrr_mom_growth_pct": mrr_growth_pct,
            "active_customers": latest["active_customers"],
            "arpu": arpu,
            "avg_nrr_pct": avg_nrr,
            "latest_logo_churn_pct": latest["logo_churn_pct"],
            "total_signups": total_signups,
            "paid_conversion_pct": round(paid_signups * 100.0 / total_signups, 2) if total_signups else 0.0,
            "anomalies_detected": len(self.detect_churn_anomalies()),
        }
