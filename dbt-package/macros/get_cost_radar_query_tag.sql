{#
    dbt Cost Radar - Query Tag Macro
    
    This macro overrides dbt's default query tag behavior.
    It sets a JSON query tag on every query dbt executes,
    enabling per-model cost attribution via QUERY_ATTRIBUTION_HISTORY.
    
    Users add this to their dbt_project.yml:
      query-tag: "{{ dbt_cost_radar.get_cost_radar_query_tag() }}"
    
    The resulting query tag looks like:
    {
        "app": "dbt_cost_radar",
        "project": "my_project",
        "model": "stg_orders",
        "model_id": "model.my_project.stg_orders",
        "resource_type": "model",
        "materialized": "incremental",
        "schema": "staging",
        "invocation_id": "abc123..."
    }
#}

{% macro get_cost_radar_query_tag() %}
    {%- set tag_dict = {} -%}
    
    {# Always set the app identifier #}
    {%- do tag_dict.update({"app": "dbt_cost_radar"}) -%}
    
    {# Project name #}
    {%- do tag_dict.update({"project": project_name}) -%}
    
    {# Model-level metadata (only available during model execution) #}
    {%- if model is defined and model is not none -%}
        {%- do tag_dict.update({
            "model": model.name | default("unknown"),
            "model_id": model.unique_id | default("unknown"),
            "resource_type": model.resource_type | default("unknown"),
            "schema": model.schema | default("unknown"),
            "package_name": model.package_name | default("unknown")
        }) -%}
        
        {# Get materialization strategy #}
        {%- if model.config is defined -%}
            {%- do tag_dict.update({
                "materialized": model.config.materialized | default("unknown"),
                "tags": model.config.tags | default([]) | join(",")
            }) -%}
        {%- endif -%}
    {%- else -%}
        {# Fallback for non-model queries (tests, hooks, etc.) #}
        {%- do tag_dict.update({
            "model": "non_model_query",
            "resource_type": "other"
        }) -%}
    {%- endif -%}
    
    {# Invocation ID links all queries in a single dbt run #}
    {%- do tag_dict.update({"invocation_id": invocation_id}) -%}
    
    {{ return(tojson(tag_dict)) }}
{% endmacro %}
