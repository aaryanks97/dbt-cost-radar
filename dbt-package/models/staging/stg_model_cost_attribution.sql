{{
    config(
        materialized='incremental',
        unique_key='model_cost_key',
        on_schema_change='append_new_columns'
    )
}}

/*
    dbt Cost Radar - Model Cost Attribution
    
    Joins QUERY_ATTRIBUTION_HISTORY with QUERY_HISTORY to extract
    per-model cost using the JSON query tags set by our macro.
    
    This model runs in YOUR Snowflake account and materializes
    cost data that gets pushed to the dbt Cost Radar API.
*/

WITH tagged_queries AS (
    SELECT
        qh.query_id,
        qh.query_text,
        qh.start_time,
        qh.end_time,
        qh.total_elapsed_time,
        qh.bytes_scanned,
        qh.bytes_spilled_to_local_storage + qh.bytes_spilled_to_remote_storage AS bytes_spilled,
        qh.rows_produced,
        qh.warehouse_name,
        qh.warehouse_size,
        qh.query_tag,
        
        -- Parse the JSON query tag
        TRY_PARSE_JSON(qh.query_tag) AS tag_json,
        
        -- Extract model metadata from tag
        TRY_PARSE_JSON(qh.query_tag):app::STRING AS tag_app,
        TRY_PARSE_JSON(qh.query_tag):project::STRING AS tag_project,
        TRY_PARSE_JSON(qh.query_tag):model::STRING AS tag_model,
        TRY_PARSE_JSON(qh.query_tag):model_id::STRING AS tag_model_id,
        TRY_PARSE_JSON(qh.query_tag):resource_type::STRING AS tag_resource_type,
        TRY_PARSE_JSON(qh.query_tag):materialized::STRING AS tag_materialized,
        TRY_PARSE_JSON(qh.query_tag):schema::STRING AS tag_schema,
        TRY_PARSE_JSON(qh.query_tag):invocation_id::STRING AS tag_invocation_id

    FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY qh
    WHERE 
        qh.query_tag LIKE '%dbt_cost_radar%'
        AND qh.execution_status = 'SUCCESS'
        {% if is_incremental() %}
            AND qh.start_time >= (SELECT COALESCE(MAX(run_date), DATEADD(DAY, -{{ var('cost_radar_lookback_days', 7) }}, CURRENT_DATE())) FROM {{ this }})
        {% else %}
            AND qh.start_time >= DATEADD(DAY, -{{ var('cost_radar_lookback_days', 7) }}, CURRENT_DATE())
        {% endif %}
),

cost_attribution AS (
    SELECT
        qah.query_id,
        qah.credits_attributed_compute,
        qah.start_time
    FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_ATTRIBUTION_HISTORY qah
    WHERE
        {% if is_incremental() %}
            qah.start_time >= (SELECT COALESCE(MAX(run_date), DATEADD(DAY, -{{ var('cost_radar_lookback_days', 7) }}, CURRENT_DATE())) FROM {{ this }})
        {% else %}
            qah.start_time >= DATEADD(DAY, -{{ var('cost_radar_lookback_days', 7) }}, CURRENT_DATE())
        {% endif %}
),

joined AS (
    SELECT
        tq.tag_model AS model_name,
        tq.tag_model_id AS model_unique_id,
        tq.tag_project AS project_name,
        tq.tag_resource_type AS resource_type,
        tq.tag_materialized AS materialized,
        tq.tag_schema AS model_schema,
        tq.warehouse_name,
        tq.warehouse_size,
        DATE_TRUNC('DAY', tq.start_time)::DATE AS run_date,
        
        -- Cost
        COALESCE(ca.credits_attributed_compute, 0) AS credits_attributed,
        
        -- Performance
        tq.total_elapsed_time,
        tq.bytes_scanned,
        tq.bytes_spilled,
        tq.rows_produced
        
    FROM tagged_queries tq
    LEFT JOIN cost_attribution ca ON tq.query_id = ca.query_id
    WHERE tq.tag_app = 'dbt_cost_radar'
        AND tq.tag_model IS NOT NULL
        AND tq.tag_model != 'non_model_query'
),

daily_model_costs AS (
    SELECT
        -- Composite key
        project_name || '|' || model_name || '|' || run_date::STRING AS model_cost_key,
        
        project_name,
        model_name,
        model_unique_id,
        resource_type,
        materialized,
        model_schema,
        warehouse_name,
        warehouse_size,
        run_date,
        
        -- Aggregated cost metrics
        SUM(credits_attributed) AS total_credits,
        SUM(credits_attributed) * {{ var('cost_radar_price_per_credit', 3.00) }} AS estimated_cost_usd,
        COUNT(*) AS total_executions,
        CASE 
            WHEN COUNT(*) > 0 THEN SUM(credits_attributed) / COUNT(*)
            ELSE 0 
        END AS avg_credits_per_run,
        
        -- Aggregated performance metrics
        AVG(total_elapsed_time) AS avg_execution_time_ms,
        MAX(total_elapsed_time) AS max_execution_time_ms,
        SUM(bytes_scanned) AS total_bytes_scanned,
        SUM(bytes_spilled) AS total_bytes_spilled,
        SUM(rows_produced) AS total_rows_produced
        
    FROM joined
    GROUP BY 1, 2, 3, 4, 5, 6, 7, 8, 9, 10
)

SELECT * FROM daily_model_costs
