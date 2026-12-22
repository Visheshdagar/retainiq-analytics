-- RetainIQ Analytics: Standalone SQL Reference Queries
-- Demonstrates CTEs, window functions (LAG), cohort indexing, and funnel attribution.

-- 1. Monthly MRR Waterfall & Net Revenue Retention (NRR)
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
        ROUND(SUM(CASE WHEN status = 'churned' THEN prev_mrr ELSE 0 END), 2) AS churned_mrr
    FROM lagged
    GROUP BY month
)
SELECT
    month,
    ending_mrr,
    new_mrr,
    expansion_mrr,
    contraction_mrr,
    churned_mrr,
    ROUND(
        ((LAG(ending_mrr) OVER (ORDER BY month) + expansion_mrr - contraction_mrr - churned_mrr) * 100.0)
        / NULLIF(LAG(ending_mrr) OVER (ORDER BY month), 0),
        2
    ) AS nrr_pct
FROM monthly
ORDER BY month;

-- 2. Cohort Retention Matrix (Month 0..11)
WITH paid_cohorts AS (
    SELECT
        customer_id,
        signup_month AS cohort_month,
        (CAST(SUBSTR(signup_month, 1, 4) AS INTEGER) * 12 + CAST(SUBSTR(signup_month, 6, 2) AS INTEGER)) AS cohort_idx
    FROM customers
    WHERE converted_to_paid = 1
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
    JOIN monthly_subscriptions ms ON ms.customer_id = pc.customer_id AND ms.mrr > 0
    GROUP BY pc.cohort_month, month_offset
)
SELECT
    a.cohort_month,
    cs.cohort_size,
    a.month_offset,
    ROUND(a.retained_customers * 100.0 / cs.cohort_size, 1) AS retention_pct
FROM activity a
JOIN cohort_sizes cs ON cs.cohort_month = a.cohort_month
ORDER BY a.cohort_month, a.month_offset;

-- 3. Onboarding-to-Paid Funnel Conversion
WITH stage_counts AS (
    SELECT stage_order, stage, COUNT(DISTINCT customer_id) AS users
    FROM funnel_events
    GROUP BY stage_order, stage
)
SELECT
    stage_order,
    stage,
    users,
    ROUND(users * 100.0 / FIRST_VALUE(users) OVER (ORDER BY stage_order), 2) AS overall_conv_pct,
    ROUND(users * 100.0 / NULLIF(LAG(users) OVER (ORDER BY stage_order), 0), 2) AS step_conv_pct
FROM stage_counts
ORDER BY stage_order;
