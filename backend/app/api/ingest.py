from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import insert, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from datetime import datetime, timezone
import uuid

from app.core.auth import validate_api_key
from app.core.database import get_db
from app.models.schemas import IngestPayload, IngestResponse
from app.models.tables import (
    model_cost_history, warehouse_daily_summary,
    dbt_projects, ingestion_log
)

router = APIRouter(prefix="/v1", tags=["ingestion"])


@router.post("/ingest", response_model=IngestResponse)
async def ingest_cost_data(
    payload: IngestPayload,
    tenant: dict = Depends(validate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """
    Receive cost data from a Snowflake Task.
    
    This is the main endpoint that the installer script's
    scheduled Task calls daily.
    """
    tenant_id = uuid.UUID(tenant["tenant_id"])

    # ── Step 1: Upsert the dbt project ──────────────────────
    project_name = payload.project_name or "default"

    project_query = select(dbt_projects.c.id).where(
        dbt_projects.c.tenant_id == tenant_id,
        dbt_projects.c.project_name == project_name,
    )
    result = await db.execute(project_query)
    project_row = result.first()

    if project_row:
        project_id = project_row.id
    else:
        project_id = uuid.uuid4()
        await db.execute(
            insert(dbt_projects).values(
                id=project_id,
                tenant_id=tenant_id,
                project_name=project_name,
                snowflake_database=payload.database,
                snowflake_warehouse=payload.warehouse,
            )
        )

    # ── Step 2: Upsert model cost records ───────────────────
    models_ingested = 0
    for record in payload.model_costs:
        try:
            run_date = datetime.strptime(record.run_date, "%Y-%m-%d").date()
        except ValueError:
            continue  # skip malformed dates

        stmt = pg_insert(model_cost_history).values(
            tenant_id=tenant_id,
            project_id=project_id,
            model_name=record.model_name,
            model_unique_id=record.model_unique_id,
            run_date=run_date,
            total_credits=record.total_credits,
            estimated_cost_usd=record.estimated_cost_usd,
            total_executions=record.total_executions,
            avg_credits_per_run=record.avg_credits_per_run,
            avg_execution_time_ms=record.avg_execution_time_ms,
            max_execution_time_ms=record.max_execution_time_ms,
            total_bytes_scanned=record.total_bytes_scanned,
            total_bytes_spilled=record.total_bytes_spilled,
            total_rows_produced=record.total_rows_produced,
            warehouse_name=record.warehouse_name,
            warehouse_size=record.warehouse_size,
        )

        # On conflict (same model + same day), update the values
        stmt = stmt.on_conflict_do_update(
            constraint="model_cost_history_tenant_id_project_id_model_name_run_date_key",
            set_={
                "total_credits": record.total_credits,
                "estimated_cost_usd": record.estimated_cost_usd,
                "total_executions": record.total_executions,
                "avg_credits_per_run": record.avg_credits_per_run,
                "avg_execution_time_ms": record.avg_execution_time_ms,
                "max_execution_time_ms": record.max_execution_time_ms,
                "total_bytes_scanned": record.total_bytes_scanned,
                "total_bytes_spilled": record.total_bytes_spilled,
                "total_rows_produced": record.total_rows_produced,
                "warehouse_name": record.warehouse_name,
                "warehouse_size": record.warehouse_size,
            },
        )

        await db.execute(stmt)
        models_ingested += 1

    # ── Step 3: Upsert warehouse summaries ──────────────────
    warehouses_ingested = 0
    for wh in payload.warehouse_summary:
        try:
            run_date = datetime.strptime(wh.run_date, "%Y-%m-%d").date()
        except ValueError:
            continue

        stmt = pg_insert(warehouse_daily_summary).values(
            tenant_id=tenant_id,
            warehouse_name=wh.warehouse_name,
            run_date=run_date,
            total_credits_used=wh.total_credits_used,
            total_credits_idle=wh.total_credits_idle,
            total_queries=wh.total_queries,
            warehouse_utilization=wh.warehouse_utilization_pct,
        )

        stmt = stmt.on_conflict_do_update(
            constraint="warehouse_daily_summary_tenant_id_warehouse_name_run_date_key",
            set_={
                "total_credits_used": wh.total_credits_used,
                "total_credits_idle": wh.total_credits_idle,
                "total_queries": wh.total_queries,
                "warehouse_utilization": wh.warehouse_utilization_pct,
            },
        )

        await db.execute(stmt)
        warehouses_ingested += 1

    # ── Step 4: Log the ingestion ───────────────────────────
    date_range = [r.run_date for r in payload.model_costs if r.run_date]
    await db.execute(
        insert(ingestion_log).values(
            tenant_id=tenant_id,
            record_count=models_ingested + warehouses_ingested,
            date_range_start=min(date_range) if date_range else None,
            date_range_end=max(date_range) if date_range else None,
            status="success",
        )
    )

    return IngestResponse(
        status="success",
        models_ingested=models_ingested,
        warehouses_ingested=warehouses_ingested,
        message=f"Ingested {models_ingested} model records and {warehouses_ingested} warehouse records.",
    )
