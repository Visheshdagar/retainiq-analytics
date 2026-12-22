"""RetainIQ Analytics: SQL-first SaaS cohort, MRR waterfall, funnel, and churn analytics."""

from .generator import build_warehouse
from .queries import AnalyticsRepository

__all__ = ["build_warehouse", "AnalyticsRepository"]
__version__ = "1.0.0"
