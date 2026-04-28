-- dbt Cost Radar - Database Schema
-- PostgreSQL (Supabase)
-- Run this to set up the database from scratch

-- ============================================================
-- EXTENSIONS
-- ============================================================
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- ============================================================
-- TENANTS (organizations / accounts)
-- ============================================================
CREATE TABLE tenants (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name            VARCHAR(255) NOT NULL,
    slug            VARCHAR(100) UNIQUE NOT NULL,  -- used in URLs
    email           VARCHAR(255) NOT NULL,
    plan            VARCHAR(50) DEFAULT 'free',     -- free, pro, enterprise
    snowflake_account VARCHAR(255),                 -- e.g., ZHTABME-NV77181
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================================
-- API KEYS (one tenant can have multiple keys)
-- ============================================================
CREATE TABLE api_keys (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id       UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    key_hash        VARCHAR(64) NOT NULL UNIQUE,    -- SHA-256 hash of the key
    key_prefix      VARCHAR(12) NOT NULL,           -- first 8 chars for identification (dcr_xxxx...)
    label           VARCHAR(255) DEFAULT 'default',
    is_active       BOOLEAN DEFAULT TRUE,
    last_used_at    TIMESTAMPTZ,
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_api_keys_hash ON api_keys(key_hash);
CREATE INDEX idx_api_keys_tenant ON api_keys(tenant_id);

-- ============================================================
-- DBT PROJECTS (a tenant may have multiple dbt projects)
-- ============================================================
CREATE TABLE dbt_projects (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id       UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    project_name    VARCHAR(255) NOT NULL,
    snowflake_database VARCHAR(255),
    snowflake_warehouse VARCHAR(255),
    default_schema  VARCHAR(255),
    dbt_version     VARCHAR(50),
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW(),

    UNIQUE(tenant_id, project_name)
);

-- ============================================================
-- MODEL COST HISTORY (the core table — one row per model per day)
-- ============================================================
CREATE TABLE model_cost_history (
    id                  BIGSERIAL PRIMARY KEY,
    tenant_id           UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    project_id          UUID NOT NULL REFERENCES dbt_projects(id) ON DELETE CASCADE,
    model_name          VARCHAR(500) NOT NULL,       -- e.g., "staging.stg_orders"
    model_unique_id     VARCHAR(500),                -- e.g., "model.my_project.stg_orders"
    run_date            DATE NOT NULL,

    -- Cost metrics
    total_credits       DECIMAL(18,8) DEFAULT 0,     -- attributed Snowflake credits
    estimated_cost_usd  DECIMAL(18,4) DEFAULT 0,     -- credits × price_per_credit
    total_executions    INTEGER DEFAULT 0,            -- how many times this model ran
    avg_credits_per_run DECIMAL(18,8) DEFAULT 0,

    -- Performance metrics
    avg_execution_time_ms   BIGINT DEFAULT 0,
    max_execution_time_ms   BIGINT DEFAULT 0,
    total_bytes_scanned     BIGINT DEFAULT 0,
    total_bytes_spilled     BIGINT DEFAULT 0,         -- spill = bad, means warehouse too small
    total_rows_produced     BIGINT DEFAULT 0,

    -- Context
    warehouse_name      VARCHAR(255),
    warehouse_size      VARCHAR(50),

    created_at          TIMESTAMPTZ DEFAULT NOW(),

    UNIQUE(tenant_id, project_id, model_name, run_date)
);

-- Partition-friendly indexes for time-range queries
CREATE INDEX idx_model_cost_tenant_date ON model_cost_history(tenant_id, run_date DESC);
CREATE INDEX idx_model_cost_model ON model_cost_history(tenant_id, model_name, run_date DESC);
CREATE INDEX idx_model_cost_project_date ON model_cost_history(project_id, run_date DESC);

-- ============================================================
-- MODEL COST BASELINES (rolling averages for anomaly detection)
-- ============================================================
CREATE TABLE model_cost_baselines (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id       UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    project_id      UUID NOT NULL REFERENCES dbt_projects(id) ON DELETE CASCADE,
    model_name      VARCHAR(500) NOT NULL,

    -- Baseline stats (recalculated daily from last 30 days)
    avg_daily_credits       DECIMAL(18,8) DEFAULT 0,
    stddev_daily_credits    DECIMAL(18,8) DEFAULT 0,
    avg_execution_time_ms   BIGINT DEFAULT 0,
    avg_bytes_scanned       BIGINT DEFAULT 0,

    last_calculated_at  TIMESTAMPTZ DEFAULT NOW(),

    UNIQUE(tenant_id, project_id, model_name)
);

-- ============================================================
-- COST ANOMALIES (detected spikes or drift)
-- ============================================================
CREATE TABLE cost_anomalies (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id       UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    project_id      UUID NOT NULL REFERENCES dbt_projects(id) ON DELETE CASCADE,
    model_name      VARCHAR(500) NOT NULL,
    detected_date   DATE NOT NULL,

    anomaly_type    VARCHAR(50) NOT NULL,  -- 'spike', 'drift', 'new_expensive'
    severity        VARCHAR(20) NOT NULL,  -- 'low', 'medium', 'high', 'critical'

    -- What happened
    actual_credits      DECIMAL(18,8),
    baseline_credits    DECIMAL(18,8),
    deviation_factor    DECIMAL(8,2),      -- e.g., 3.5 means 3.5x the baseline

    -- AI recommendation (filled async by Claude)
    ai_recommendation   TEXT,

    -- Status
    status          VARCHAR(50) DEFAULT 'open',  -- open, acknowledged, resolved
    resolved_at     TIMESTAMPTZ,

    created_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_anomalies_tenant_status ON cost_anomalies(tenant_id, status, detected_date DESC);

-- ============================================================
-- ALERT CONFIGURATIONS
-- ============================================================
CREATE TABLE alert_configs (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id       UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,

    -- What to alert on
    alert_type      VARCHAR(50) NOT NULL,   -- 'cost_spike', 'daily_budget', 'model_threshold'
    threshold_value DECIMAL(18,4),           -- depends on alert_type
    model_filter    VARCHAR(500),            -- NULL = all models, or specific model name

    -- Where to send
    slack_webhook_url   TEXT,
    email_recipients    TEXT[],              -- array of email addresses

    is_active       BOOLEAN DEFAULT TRUE,
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================================
-- WAREHOUSE SUMMARY (daily aggregate per warehouse)
-- ============================================================
CREATE TABLE warehouse_daily_summary (
    id              BIGSERIAL PRIMARY KEY,
    tenant_id       UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    warehouse_name  VARCHAR(255) NOT NULL,
    run_date        DATE NOT NULL,

    total_credits_used      DECIMAL(18,8) DEFAULT 0,
    total_credits_idle      DECIMAL(18,8) DEFAULT 0,  -- credits wasted on idle time
    total_queries           INTEGER DEFAULT 0,
    total_execution_time_ms BIGINT DEFAULT 0,
    warehouse_utilization   DECIMAL(5,2),              -- percentage (0-100)

    created_at      TIMESTAMPTZ DEFAULT NOW(),

    UNIQUE(tenant_id, warehouse_name, run_date)
);

-- ============================================================
-- INGESTION LOG (track what data has been received)
-- ============================================================
CREATE TABLE ingestion_log (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id       UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    ingested_at     TIMESTAMPTZ DEFAULT NOW(),
    record_count    INTEGER DEFAULT 0,
    date_range_start DATE,
    date_range_end  DATE,
    status          VARCHAR(50) DEFAULT 'success',  -- success, partial, failed
    error_message   TEXT
);

-- ============================================================
-- FUNCTIONS
-- ============================================================

-- Auto-update updated_at timestamp
CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_tenants_updated
    BEFORE UPDATE ON tenants
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();

CREATE TRIGGER trg_dbt_projects_updated
    BEFORE UPDATE ON dbt_projects
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();

-- ============================================================
-- ROW LEVEL SECURITY (Supabase)
-- ============================================================
-- When deploying to Supabase, enable RLS on all tables:
-- ALTER TABLE model_cost_history ENABLE ROW LEVEL SECURITY;
-- CREATE POLICY "tenant_isolation" ON model_cost_history
--   USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
