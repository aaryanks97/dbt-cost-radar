from sqlalchemy import (
    MetaData, Table, Column, String, Boolean, Integer, BigInteger,
    Numeric, Date, DateTime, Text, ARRAY, ForeignKey,
    UniqueConstraint, Index
)
from sqlalchemy.dialects.postgresql import UUID
from datetime import datetime, timezone
import uuid

metadata = MetaData()

# ============================================================
# TENANTS
# ============================================================
tenants = Table(
    "tenants", metadata,
    Column("id", UUID(as_uuid=True), primary_key=True, default=uuid.uuid4),
    Column("name", String(255), nullable=False),
    Column("slug", String(100), unique=True, nullable=False),
    Column("email", String(255), nullable=False),
    Column("plan", String(50), default="free"),
    Column("snowflake_account", String(255)),
    Column("created_at", DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)),
    Column("updated_at", DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)),
)

# ============================================================
# API KEYS
# ============================================================
api_keys = Table(
    "api_keys", metadata,
    Column("id", UUID(as_uuid=True), primary_key=True, default=uuid.uuid4),
    Column("tenant_id", UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
    Column("key_hash", String(64), unique=True, nullable=False),
    Column("key_prefix", String(12), nullable=False),
    Column("label", String(255), default="default"),
    Column("is_active", Boolean, default=True),
    Column("last_used_at", DateTime(timezone=True)),
    Column("created_at", DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)),
)

# ============================================================
# DBT PROJECTS
# ============================================================
dbt_projects = Table(
    "dbt_projects", metadata,
    Column("id", UUID(as_uuid=True), primary_key=True, default=uuid.uuid4),
    Column("tenant_id", UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
    Column("project_name", String(255), nullable=False),
    Column("snowflake_database", String(255)),
    Column("snowflake_warehouse", String(255)),
    Column("default_schema", String(255)),
    Column("dbt_version", String(50)),
    Column("created_at", DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)),
    Column("updated_at", DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)),
    UniqueConstraint("tenant_id", "project_name"),
)

# ============================================================
# MODEL COST HISTORY
# ============================================================
model_cost_history = Table(
    "model_cost_history", metadata,
    Column("id", BigInteger, primary_key=True, autoincrement=True),
    Column("tenant_id", UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
    Column("project_id", UUID(as_uuid=True), ForeignKey("dbt_projects.id", ondelete="CASCADE"), nullable=False),
    Column("model_name", String(500), nullable=False),
    Column("model_unique_id", String(500)),
    Column("run_date", Date, nullable=False),
    Column("total_credits", Numeric(18, 8), default=0),
    Column("estimated_cost_usd", Numeric(18, 4), default=0),
    Column("total_executions", Integer, default=0),
    Column("avg_credits_per_run", Numeric(18, 8), default=0),
    Column("avg_execution_time_ms", BigInteger, default=0),
    Column("max_execution_time_ms", BigInteger, default=0),
    Column("total_bytes_scanned", BigInteger, default=0),
    Column("total_bytes_spilled", BigInteger, default=0),
    Column("total_rows_produced", BigInteger, default=0),
    Column("warehouse_name", String(255)),
    Column("warehouse_size", String(50)),
    Column("created_at", DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)),
    UniqueConstraint("tenant_id", "project_id", "model_name", "run_date"),
    Index("idx_model_cost_tenant_date", "tenant_id", "run_date"),
    Index("idx_model_cost_model", "tenant_id", "model_name", "run_date"),
)

# ============================================================
# COST ANOMALIES
# ============================================================
cost_anomalies = Table(
    "cost_anomalies", metadata,
    Column("id", UUID(as_uuid=True), primary_key=True, default=uuid.uuid4),
    Column("tenant_id", UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
    Column("project_id", UUID(as_uuid=True), ForeignKey("dbt_projects.id", ondelete="CASCADE"), nullable=False),
    Column("model_name", String(500), nullable=False),
    Column("detected_date", Date, nullable=False),
    Column("anomaly_type", String(50), nullable=False),
    Column("severity", String(20), nullable=False),
    Column("actual_credits", Numeric(18, 8)),
    Column("baseline_credits", Numeric(18, 8)),
    Column("deviation_factor", Numeric(8, 2)),
    Column("ai_recommendation", Text),
    Column("status", String(50), default="open"),
    Column("resolved_at", DateTime(timezone=True)),
    Column("created_at", DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)),
    Index("idx_anomalies_tenant_status", "tenant_id", "status", "detected_date"),
)

# ============================================================
# ALERT CONFIGS
# ============================================================
alert_configs = Table(
    "alert_configs", metadata,
    Column("id", UUID(as_uuid=True), primary_key=True, default=uuid.uuid4),
    Column("tenant_id", UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
    Column("alert_type", String(50), nullable=False),
    Column("threshold_value", Numeric(18, 4)),
    Column("model_filter", String(500)),
    Column("slack_webhook_url", Text),
    Column("email_recipients", ARRAY(String)),
    Column("is_active", Boolean, default=True),
    Column("created_at", DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)),
)

# ============================================================
# WAREHOUSE DAILY SUMMARY
# ============================================================
warehouse_daily_summary = Table(
    "warehouse_daily_summary", metadata,
    Column("id", BigInteger, primary_key=True, autoincrement=True),
    Column("tenant_id", UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
    Column("warehouse_name", String(255), nullable=False),
    Column("run_date", Date, nullable=False),
    Column("total_credits_used", Numeric(18, 8), default=0),
    Column("total_credits_idle", Numeric(18, 8), default=0),
    Column("total_queries", Integer, default=0),
    Column("total_execution_time_ms", BigInteger, default=0),
    Column("warehouse_utilization", Numeric(5, 2)),
    Column("created_at", DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)),
    UniqueConstraint("tenant_id", "warehouse_name", "run_date"),
)

# ============================================================
# INGESTION LOG
# ============================================================
ingestion_log = Table(
    "ingestion_log", metadata,
    Column("id", UUID(as_uuid=True), primary_key=True, default=uuid.uuid4),
    Column("tenant_id", UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
    Column("ingested_at", DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)),
    Column("record_count", Integer, default=0),
    Column("date_range_start", Date),
    Column("date_range_end", Date),
    Column("status", String(50), default="success"),
    Column("error_message", Text),
)
