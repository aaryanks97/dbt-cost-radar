-- ============================================================
-- dbt Cost Radar — Snowflake Installer
-- ============================================================
-- 
-- Run this script in Snowsight (or any Snowflake client) to set up
-- the scheduled data push from your Snowflake to dbt Cost Radar.
--
-- Prerequisites:
--   1. You've installed the dbt-cost-radar dbt package
--   2. You've run `dbt run --select dbt_cost_radar` at least once
--   3. You have your API key from https://dbtcostradar.dev
--
-- What this script does:
--   1. Creates a dedicated schema for Cost Radar objects
--   2. Creates a network rule + external access integration (for HTTPS calls)
--   3. Creates a stored procedure that exports cost data as JSON
--   4. Creates a daily scheduled Task to run the export
--
-- Estimated Snowflake cost: <0.01 credits/day (runs on XS warehouse)
-- ============================================================

-- ⚠️ CONFIGURE THESE BEFORE RUNNING:
SET api_key = 'YOUR_API_KEY_HERE';
SET api_endpoint = 'https://api.dbtcostradar.dev/v1/ingest';
SET cost_radar_database = 'ANALYTICS';           -- database where dbt materializes cost_radar models
SET cost_radar_schema = 'COST_RADAR';            -- schema where cost_radar models live
SET scheduler_warehouse = 'TRANSFORM_WH';        -- warehouse to run the daily task (XS is fine)
SET price_per_credit = 3.00;                     -- your Snowflake credit price in USD

-- ============================================================
-- Step 1: Create network rule for outbound HTTPS
-- ============================================================
USE ROLE SYSADMIN;

CREATE NETWORK RULE IF NOT EXISTS COST_RADAR_NETWORK_RULE
    TYPE = HOST_PORT
    MODE = EGRESS
    VALUE_LIST = ('api.dbtcostradar.dev:443');

CREATE OR REPLACE EXTERNAL ACCESS INTEGRATION COST_RADAR_ACCESS
    ALLOWED_NETWORK_RULES = (COST_RADAR_NETWORK_RULE)
    ENABLED = TRUE;

-- ============================================================
-- Step 2: Create the export stored procedure
-- ============================================================
CREATE OR REPLACE PROCEDURE COST_RADAR_EXPORT_DATA(
    P_API_KEY VARCHAR,
    P_API_ENDPOINT VARCHAR,
    P_DATABASE VARCHAR,
    P_SCHEMA VARCHAR,
    P_PRICE_PER_CREDIT FLOAT
)
RETURNS VARIANT
LANGUAGE PYTHON
RUNTIME_VERSION = '3.11'
PACKAGES = ('snowflake-snowpark-python', 'requests')
HANDLER = 'export_data'
EXTERNAL_ACCESS_INTEGRATIONS = (COST_RADAR_ACCESS)
AS
$$
import json
import requests
from datetime import datetime, timedelta

def export_data(session, p_api_key, p_api_endpoint, p_database, p_schema, p_price_per_credit):
    """
    Reads the materialized cost tables and POSTs the data
    to the dbt Cost Radar API.
    """
    try:
        # Query model cost data from the last 7 days
        model_cost_query = f"""
            SELECT 
                model_name,
                model_unique_id,
                run_date::STRING AS run_date,
                total_credits,
                estimated_cost_usd,
                total_executions,
                avg_credits_per_run,
                avg_execution_time_ms,
                max_execution_time_ms,
                total_bytes_scanned,
                total_bytes_spilled,
                total_rows_produced,
                warehouse_name,
                warehouse_size
            FROM {p_database}.{p_schema}.stg_model_cost_attribution
            WHERE run_date >= DATEADD(DAY, -7, CURRENT_DATE())
        """
        
        model_costs_df = session.sql(model_cost_query).collect()
        model_costs = [row.as_dict() for row in model_costs_df]
        
        # Query warehouse summary
        warehouse_query = f"""
            SELECT
                warehouse_name,
                run_date::STRING AS run_date,
                total_credits_used,
                total_credits_idle,
                total_queries,
                warehouse_utilization_pct
            FROM {p_database}.{p_schema}.stg_warehouse_daily_summary
            WHERE run_date >= DATEADD(DAY, -7, CURRENT_DATE())
        """
        
        warehouse_df = session.sql(warehouse_query).collect()
        warehouse_summary = [row.as_dict() for row in warehouse_df]
        
        # Build payload
        payload = {
            "exported_at": datetime.utcnow().isoformat(),
            "price_per_credit": p_price_per_credit,
            "model_costs": model_costs,
            "warehouse_summary": warehouse_summary
        }
        
        # POST to API
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {p_api_key}"
        }
        
        response = requests.post(
            p_api_endpoint,
            json=payload,
            headers=headers,
            timeout=30
        )
        
        return {
            "status": "success" if response.status_code == 200 else "error",
            "status_code": response.status_code,
            "models_exported": len(model_costs),
            "warehouses_exported": len(warehouse_summary),
            "response": response.text[:500]
        }
        
    except Exception as e:
        return {
            "status": "error",
            "error": str(e)
        }
$$;

-- ============================================================
-- Step 3: Create the daily scheduled Task
-- ============================================================
CREATE OR REPLACE TASK COST_RADAR_DAILY_EXPORT
    WAREHOUSE = IDENTIFIER($scheduler_warehouse)
    SCHEDULE = 'USING CRON 0 6 * * * UTC'  -- Runs daily at 6 AM UTC
    COMMENT = 'dbt Cost Radar: Daily cost data export'
AS
    CALL COST_RADAR_EXPORT_DATA(
        $api_key,
        $api_endpoint,
        $cost_radar_database,
        $cost_radar_schema,
        $price_per_credit
    );

-- Enable the task
ALTER TASK COST_RADAR_DAILY_EXPORT RESUME;

-- ============================================================
-- Step 4: Verify setup
-- ============================================================
-- Check task is created and scheduled:
SHOW TASKS LIKE 'COST_RADAR%';

-- Run manually to test (optional):
-- EXECUTE TASK COST_RADAR_DAILY_EXPORT;

-- Check task history:
-- SELECT * FROM TABLE(INFORMATION_SCHEMA.TASK_HISTORY())
-- WHERE NAME = 'COST_RADAR_DAILY_EXPORT'
-- ORDER BY SCHEDULED_TIME DESC LIMIT 5;

SELECT 'dbt Cost Radar installed successfully! ✅' AS status,
       'Task will run daily at 6 AM UTC' AS schedule,
       'Run EXECUTE TASK COST_RADAR_DAILY_EXPORT to test now' AS next_step;
