"""
Anomaly Detection Service

Runs daily (via APScheduler or cron) to:
1. Calculate baselines for each model (rolling 30-day average + stddev)
2. Compare today's cost against the baseline
3. Flag anomalies that exceed the threshold
4. Optionally generate AI recommendations via Claude
"""

from sqlalchemy import select, func, insert, update, and_
from sqlalchemy.ext.asyncio import AsyncSession
from datetime import date, timedelta
from decimal import Decimal
import uuid

from app.models.tables import model_cost_history, cost_anomalies
from app.core.config import get_settings

settings = get_settings()


async def detect_anomalies_for_tenant(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    target_date: date | None = None,
) -> list[dict]:
    """
    Detect cost anomalies for all models of a tenant.
    
    Algorithm:
    1. For each model, calculate the 30-day rolling average and stddev
    2. Compare the target_date's cost against this baseline
    3. If cost > avg + (threshold_sigma * stddev), flag as anomaly
    
    Returns list of detected anomalies.
    """
    if target_date is None:
        target_date = date.today() - timedelta(days=1)  # yesterday

    baseline_start = target_date - timedelta(days=30)
    threshold_sigma = settings.anomaly_threshold_sigma

    # ── Step 1: Get all models with data on target_date ─────
    today_costs_q = (
        select(
            model_cost_history.c.model_name,
            model_cost_history.c.project_id,
            model_cost_history.c.total_credits,
        )
        .where(
            model_cost_history.c.tenant_id == tenant_id,
            model_cost_history.c.run_date == target_date,
        )
    )
    today_costs = await db.execute(today_costs_q)
    today_rows = today_costs.fetchall()

    detected = []

    for row in today_rows:
        model_name = row.model_name
        project_id = row.project_id
        actual_credits = float(row.total_credits)

        # ── Step 2: Calculate baseline (30-day, excluding target_date) ──
        baseline_q = select(
            func.avg(model_cost_history.c.total_credits).label("avg_credits"),
            func.stddev(model_cost_history.c.total_credits).label("stddev_credits"),
            func.count().label("data_points"),
        ).where(
            model_cost_history.c.tenant_id == tenant_id,
            model_cost_history.c.model_name == model_name,
            model_cost_history.c.run_date >= baseline_start,
            model_cost_history.c.run_date < target_date,
        )

        baseline = await db.execute(baseline_q)
        baseline_row = baseline.first()

        if not baseline_row or baseline_row.data_points < 3:
            # Not enough data for a meaningful baseline
            continue

        avg_credits = float(baseline_row.avg_credits or 0)
        stddev_credits = float(baseline_row.stddev_credits or 0)

        if avg_credits == 0:
            continue

        # ── Step 3: Check if anomalous ──────────────────────
        upper_bound = avg_credits + (threshold_sigma * stddev_credits)
        
        if actual_credits > upper_bound and stddev_credits > 0:
            deviation_factor = round(actual_credits / avg_credits, 2)

            # Classify severity
            if deviation_factor >= 5.0:
                severity = "critical"
            elif deviation_factor >= 3.0:
                severity = "high"
            elif deviation_factor >= 2.0:
                severity = "medium"
            else:
                severity = "low"

            # Classify type
            anomaly_type = "spike"  # could also be "drift" for gradual increases

            anomaly = {
                "tenant_id": tenant_id,
                "project_id": project_id,
                "model_name": model_name,
                "detected_date": target_date,
                "anomaly_type": anomaly_type,
                "severity": severity,
                "actual_credits": actual_credits,
                "baseline_credits": avg_credits,
                "deviation_factor": deviation_factor,
                "status": "open",
            }

            # Insert anomaly
            await db.execute(insert(cost_anomalies).values(**anomaly))
            detected.append(anomaly)

    return detected


async def get_ai_recommendation(model_name: str, anomaly: dict) -> str | None:
    """
    Use Claude to generate an optimization recommendation
    for an anomalous model.
    """
    if not settings.anthropic_api_key:
        return None

    try:
        import anthropic

        client = anthropic.Anthropic(api_key=settings.anthropic_api_key)

        prompt = f"""You are a Snowflake cost optimization expert. A dbt model has triggered a cost anomaly alert.

Model: {model_name}
Today's credits: {anomaly['actual_credits']:.6f}
30-day average: {anomaly['baseline_credits']:.6f}
Deviation: {anomaly['deviation_factor']}x the baseline
Severity: {anomaly['severity']}

Based on common Snowflake cost patterns, provide 2-3 specific, actionable recommendations to investigate and reduce this model's cost. Be concise and practical — the reader is a data engineer.

Consider:
- Was the warehouse oversized for this workload?
- Could the model benefit from incremental materialization?
- Are there missing filters causing full table scans?
- Could clustering keys reduce bytes scanned?
- Is the model running too frequently?

Keep your response under 200 words."""

        response = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=300,
            messages=[{"role": "user", "content": prompt}],
        )

        return response.content[0].text

    except Exception:
        return None
