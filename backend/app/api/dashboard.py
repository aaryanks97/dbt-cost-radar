from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, func, text, case, and_
from sqlalchemy.ext.asyncio import AsyncSession
from datetime import date, timedelta
import uuid

from app.core.auth import validate_api_key
from app.core.database import get_db
from app.models.schemas import (
    DashboardOverview, ModelCostSummary, ModelCostTrend, AnomalyDetail
)
from app.models.tables import (
    model_cost_history, warehouse_daily_summary, cost_anomalies
)

router = APIRouter(prefix="/v1/dashboard", tags=["dashboard"])


@router.get("/overview", response_model=DashboardOverview)
async def get_dashboard_overview(
    tenant: dict = Depends(validate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """
    Returns the main dashboard overview:
    - Total cost last 7 days vs prior 7 days
    - Top expensive models with trends
    - Open anomalies count
    - Average warehouse utilization
    """
    tenant_id = uuid.UUID(tenant["tenant_id"])
    today = date.today()
    seven_days_ago = today - timedelta(days=7)
    fourteen_days_ago = today - timedelta(days=14)

    # ── Total cost: current 7 days ──────────────────────────
    current_cost_q = select(
        func.coalesce(func.sum(model_cost_history.c.estimated_cost_usd), 0)
    ).where(
        model_cost_history.c.tenant_id == tenant_id,
        model_cost_history.c.run_date >= seven_days_ago,
    )
    current_cost = (await db.execute(current_cost_q)).scalar()

    # ── Total cost: prior 7 days ────────────────────────────
    prior_cost_q = select(
        func.coalesce(func.sum(model_cost_history.c.estimated_cost_usd), 0)
    ).where(
        model_cost_history.c.tenant_id == tenant_id,
        model_cost_history.c.run_date >= fourteen_days_ago,
        model_cost_history.c.run_date < seven_days_ago,
    )
    prior_cost = (await db.execute(prior_cost_q)).scalar()

    cost_change_pct = 0.0
    if prior_cost and prior_cost > 0:
        cost_change_pct = round(((current_cost - prior_cost) / prior_cost) * 100, 1)

    # ── Total models tracked ────────────────────────────────
    models_count_q = select(
        func.count(func.distinct(model_cost_history.c.model_name))
    ).where(
        model_cost_history.c.tenant_id == tenant_id,
        model_cost_history.c.run_date >= seven_days_ago,
    )
    total_models = (await db.execute(models_count_q)).scalar()

    # ── Open anomalies ──────────────────────────────────────
    anomalies_q = select(func.count()).where(
        cost_anomalies.c.tenant_id == tenant_id,
        cost_anomalies.c.status == "open",
    )
    open_anomalies = (await db.execute(anomalies_q)).scalar()

    # ── Top 10 most expensive models (last 7 days) ──────────
    top_models_q = (
        select(
            model_cost_history.c.model_name,
            func.sum(model_cost_history.c.total_credits).label("total_credits_7d"),
            func.sum(model_cost_history.c.estimated_cost_usd).label("total_cost_usd_7d"),
            func.avg(model_cost_history.c.total_credits).label("avg_daily_credits"),
            func.sum(model_cost_history.c.total_executions).label("total_executions_7d"),
            func.max(model_cost_history.c.warehouse_name).label("warehouse_name"),
        )
        .where(
            model_cost_history.c.tenant_id == tenant_id,
            model_cost_history.c.run_date >= seven_days_ago,
        )
        .group_by(model_cost_history.c.model_name)
        .order_by(func.sum(model_cost_history.c.total_credits).desc())
        .limit(10)
    )
    top_models_result = await db.execute(top_models_q)

    top_models = []
    for row in top_models_result:
        top_models.append(ModelCostSummary(
            model_name=row.model_name,
            total_credits_7d=float(row.total_credits_7d or 0),
            total_cost_usd_7d=float(row.total_cost_usd_7d or 0),
            avg_daily_credits=float(row.avg_daily_credits or 0),
            total_executions_7d=int(row.total_executions_7d or 0),
            trend="stable",  # TODO: calculate from prior period comparison
            change_pct=0.0,
            warehouse_name=row.warehouse_name,
        ))

    # ── Average warehouse utilization ───────────────────────
    util_q = select(
        func.coalesce(func.avg(warehouse_daily_summary.c.warehouse_utilization), 0)
    ).where(
        warehouse_daily_summary.c.tenant_id == tenant_id,
        warehouse_daily_summary.c.run_date >= seven_days_ago,
    )
    avg_utilization = (await db.execute(util_q)).scalar()

    return DashboardOverview(
        total_cost_7d=float(current_cost),
        total_cost_prior_7d=float(prior_cost),
        cost_change_pct=cost_change_pct,
        total_models_tracked=total_models or 0,
        total_anomalies_open=open_anomalies or 0,
        top_models=top_models,
        warehouse_utilization_avg=float(avg_utilization or 0),
    )


@router.get("/models/{model_name}/trend", response_model=list[ModelCostTrend])
async def get_model_cost_trend(
    model_name: str,
    days: int = Query(default=30, le=90),
    tenant: dict = Depends(validate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """Returns daily cost trend for a specific model."""
    tenant_id = uuid.UUID(tenant["tenant_id"])
    start_date = date.today() - timedelta(days=days)

    query = (
        select(
            model_cost_history.c.run_date,
            model_cost_history.c.total_credits,
            model_cost_history.c.estimated_cost_usd,
            model_cost_history.c.total_executions,
            model_cost_history.c.avg_execution_time_ms,
        )
        .where(
            model_cost_history.c.tenant_id == tenant_id,
            model_cost_history.c.model_name == model_name,
            model_cost_history.c.run_date >= start_date,
        )
        .order_by(model_cost_history.c.run_date.asc())
    )

    result = await db.execute(query)

    return [
        ModelCostTrend(
            run_date=str(row.run_date),
            total_credits=float(row.total_credits or 0),
            estimated_cost_usd=float(row.estimated_cost_usd or 0),
            total_executions=int(row.total_executions or 0),
            avg_execution_time_ms=int(row.avg_execution_time_ms or 0),
        )
        for row in result
    ]


@router.get("/anomalies", response_model=list[AnomalyDetail])
async def get_anomalies(
    status: str = Query(default="open"),
    limit: int = Query(default=20, le=100),
    tenant: dict = Depends(validate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """Returns detected cost anomalies."""
    tenant_id = uuid.UUID(tenant["tenant_id"])

    query = (
        select(cost_anomalies)
        .where(
            cost_anomalies.c.tenant_id == tenant_id,
            cost_anomalies.c.status == status,
        )
        .order_by(cost_anomalies.c.detected_date.desc())
        .limit(limit)
    )

    result = await db.execute(query)

    return [
        AnomalyDetail(
            id=str(row.id),
            model_name=row.model_name,
            detected_date=str(row.detected_date),
            anomaly_type=row.anomaly_type,
            severity=row.severity,
            actual_credits=float(row.actual_credits or 0),
            baseline_credits=float(row.baseline_credits or 0),
            deviation_factor=float(row.deviation_factor or 0),
            ai_recommendation=row.ai_recommendation,
            status=row.status,
        )
        for row in result
    ]
