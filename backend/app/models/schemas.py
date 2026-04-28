from pydantic import BaseModel, Field
from typing import Optional
from datetime import date, datetime
from uuid import UUID


# ============================================================
# INGESTION (what Snowflake sends us)
# ============================================================

class ModelCostRecord(BaseModel):
    """A single model's cost data for one day."""
    model_name: str
    model_unique_id: Optional[str] = None
    run_date: str  # YYYY-MM-DD string from Snowflake
    total_credits: float = 0
    estimated_cost_usd: float = 0
    total_executions: int = 0
    avg_credits_per_run: float = 0
    avg_execution_time_ms: int = 0
    max_execution_time_ms: int = 0
    total_bytes_scanned: int = 0
    total_bytes_spilled: int = 0
    total_rows_produced: int = 0
    warehouse_name: Optional[str] = None
    warehouse_size: Optional[str] = None


class WarehouseSummaryRecord(BaseModel):
    """A single warehouse's daily summary."""
    warehouse_name: str
    run_date: str
    total_credits_used: float = 0
    total_credits_idle: float = 0
    total_queries: int = 0
    warehouse_utilization_pct: float = 0


class IngestPayload(BaseModel):
    """The complete payload sent by the Snowflake Task."""
    exported_at: str
    price_per_credit: float = 3.0
    project_name: Optional[str] = "default"
    database: Optional[str] = None
    warehouse: Optional[str] = None
    model_costs: list[ModelCostRecord] = []
    warehouse_summary: list[WarehouseSummaryRecord] = []


class IngestResponse(BaseModel):
    status: str
    models_ingested: int
    warehouses_ingested: int
    message: str


# ============================================================
# DASHBOARD API RESPONSES
# ============================================================

class ModelCostSummary(BaseModel):
    """Summary of a model's cost for the dashboard."""
    model_name: str
    total_credits_7d: float
    total_cost_usd_7d: float
    avg_daily_credits: float
    total_executions_7d: int
    trend: str  # 'up', 'down', 'stable'
    change_pct: float  # percentage change vs prior 7 days
    warehouse_name: Optional[str] = None


class DashboardOverview(BaseModel):
    """Top-level dashboard data."""
    total_cost_7d: float
    total_cost_prior_7d: float
    cost_change_pct: float
    total_models_tracked: int
    total_anomalies_open: int
    top_models: list[ModelCostSummary]
    warehouse_utilization_avg: float


class ModelCostTrend(BaseModel):
    """Daily cost data for a specific model's trend chart."""
    run_date: str
    total_credits: float
    estimated_cost_usd: float
    total_executions: int
    avg_execution_time_ms: int


class AnomalyDetail(BaseModel):
    """A detected cost anomaly."""
    id: str
    model_name: str
    detected_date: str
    anomaly_type: str
    severity: str
    actual_credits: float
    baseline_credits: float
    deviation_factor: float
    ai_recommendation: Optional[str] = None
    status: str


# ============================================================
# TENANT / AUTH
# ============================================================

class TenantCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=255)
    email: str = Field(..., min_length=5, max_length=255)
    snowflake_account: Optional[str] = None


class TenantResponse(BaseModel):
    id: str
    name: str
    slug: str
    email: str
    plan: str
    api_key: Optional[str] = None  # only returned on creation


class AlertConfigCreate(BaseModel):
    alert_type: str  # 'cost_spike', 'daily_budget', 'model_threshold'
    threshold_value: Optional[float] = None
    model_filter: Optional[str] = None
    slack_webhook_url: Optional[str] = None
    email_recipients: Optional[list[str]] = None
