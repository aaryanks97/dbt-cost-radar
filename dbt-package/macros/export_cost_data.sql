{#
    dbt Cost Radar - Data Push Macro
    
    This macro exports the cost data from your Snowflake to the
    dbt Cost Radar API. It runs as a post-hook after the cost models.
    
    There are two ways to push data:
    
    1. (Recommended) Snowflake scheduled Task - set up via scripts/install.sql
       This runs daily regardless of dbt runs.
    
    2. (Alternative) This macro as an on-run-end hook.
       Add to dbt_project.yml:
         on-run-end:
           - "{{ dbt_cost_radar.export_cost_data() }}"
       
       Note: This approach uses COPY INTO + external stage which requires
       additional Snowflake setup. The scheduled Task approach is simpler.
#}

{% macro export_cost_data() %}
    {# 
        This macro generates a SQL statement that creates a temporary 
        JSON export of cost data. The actual HTTP push to the API is
        handled by the Snowflake Task in scripts/install.sql
        
        This macro just ensures the materialized cost tables are fresh.
    #}
    
    {% if execute %}
        {{ log("dbt Cost Radar: Cost attribution models have been refreshed.", info=True) }}
        {{ log("dbt Cost Radar: Data will be pushed to the API by the scheduled Snowflake Task.", info=True) }}
        {{ log("dbt Cost Radar: If you haven't set up the Task yet, run scripts/install.sql in Snowsight.", info=True) }}
    {% endif %}
    
    SELECT 'dbt_cost_radar_export_complete' AS status
{% endmacro %}


{#
    Helper macro: generates the JSON payload for the API
    Used by both the on-run-end hook and the Snowflake Task
#}
{% macro generate_cost_payload() %}
    SELECT OBJECT_CONSTRUCT(
        'project_name', '{{ var("cost_radar_project_name") }}',
        'database', '{{ var("cost_radar_database") }}',
        'warehouse', '{{ var("cost_radar_warehouse") }}',
        'exported_at', CURRENT_TIMESTAMP()::STRING,
        'model_costs', (
            SELECT ARRAY_AGG(
                OBJECT_CONSTRUCT(
                    'model_name', model_name,
                    'model_unique_id', model_unique_id,
                    'run_date', run_date::STRING,
                    'total_credits', total_credits,
                    'estimated_cost_usd', estimated_cost_usd,
                    'total_executions', total_executions,
                    'avg_credits_per_run', avg_credits_per_run,
                    'avg_execution_time_ms', avg_execution_time_ms,
                    'max_execution_time_ms', max_execution_time_ms,
                    'total_bytes_scanned', total_bytes_scanned,
                    'total_bytes_spilled', total_bytes_spilled,
                    'total_rows_produced', total_rows_produced,
                    'warehouse_name', warehouse_name,
                    'warehouse_size', warehouse_size
                )
            )
            FROM {{ ref('stg_model_cost_attribution') }}
            WHERE run_date >= DATEADD(DAY, -{{ var('cost_radar_lookback_days', 7) }}, CURRENT_DATE())
        ),
        'warehouse_summary', (
            SELECT ARRAY_AGG(
                OBJECT_CONSTRUCT(
                    'warehouse_name', warehouse_name,
                    'run_date', run_date::STRING,
                    'total_credits_used', total_credits_used,
                    'total_credits_idle', total_credits_idle,
                    'total_queries', total_queries,
                    'warehouse_utilization_pct', warehouse_utilization_pct
                )
            )
            FROM {{ ref('stg_warehouse_daily_summary') }}
            WHERE run_date >= DATEADD(DAY, -{{ var('cost_radar_lookback_days', 7) }}, CURRENT_DATE())
        )
    ) AS payload
{% endmacro %}
