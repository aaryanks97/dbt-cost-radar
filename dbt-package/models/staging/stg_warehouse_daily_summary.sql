{{
    config(
        materialized='incremental',
        unique_key='warehouse_day_key'
    )
}}

/*
    dbt Cost Radar - Warehouse Daily Summary
    
    Calculates warehouse utilization and idle time cost.
    Helps users understand how much they waste on idle compute.
*/

WITH warehouse_metering AS (
    SELECT
        warehouse_name,
        DATE_TRUNC('DAY', start_time)::DATE AS run_date,
        SUM(credits_used_compute) AS credits_used_compute,
        SUM(credits_attributed_compute_queries) AS credits_for_queries
    FROM SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_METERING_HISTORY
    WHERE
        {% if is_incremental() %}
            start_time >= (SELECT COALESCE(MAX(run_date), DATEADD(DAY, -{{ var('cost_radar_lookback_days', 7) }}, CURRENT_DATE())) FROM {{ this }})
        {% else %}
            start_time >= DATEADD(DAY, -{{ var('cost_radar_lookback_days', 7) }}, CURRENT_DATE())
        {% endif %}
        AND start_time < CURRENT_DATE()
    GROUP BY 1, 2
),

query_stats AS (
    SELECT
        warehouse_name,
        DATE_TRUNC('DAY', start_time)::DATE AS run_date,
        COUNT(*) AS total_queries,
        SUM(total_elapsed_time) AS total_execution_time_ms
    FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
    WHERE
        execution_status = 'SUCCESS'
        {% if is_incremental() %}
            AND start_time >= (SELECT COALESCE(MAX(run_date), DATEADD(DAY, -{{ var('cost_radar_lookback_days', 7) }}, CURRENT_DATE())) FROM {{ this }})
        {% else %}
            AND start_time >= DATEADD(DAY, -{{ var('cost_radar_lookback_days', 7) }}, CURRENT_DATE())
        {% endif %}
        AND start_time < CURRENT_DATE()
    GROUP BY 1, 2
)

SELECT
    wm.warehouse_name || '|' || wm.run_date::STRING AS warehouse_day_key,
    wm.warehouse_name,
    wm.run_date,
    wm.credits_used_compute AS total_credits_used,
    (wm.credits_used_compute - COALESCE(wm.credits_for_queries, 0)) AS total_credits_idle,
    COALESCE(qs.total_queries, 0) AS total_queries,
    COALESCE(qs.total_execution_time_ms, 0) AS total_execution_time_ms,
    CASE
        WHEN wm.credits_used_compute > 0 
        THEN ROUND((COALESCE(wm.credits_for_queries, 0) / wm.credits_used_compute) * 100, 2)
        ELSE 0
    END AS warehouse_utilization_pct

FROM warehouse_metering wm
LEFT JOIN query_stats qs 
    ON wm.warehouse_name = qs.warehouse_name 
    AND wm.run_date = qs.run_date
