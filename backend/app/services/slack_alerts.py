"""
Slack Alert Service

Sends cost anomaly notifications to Slack via incoming webhooks.
Each tenant configures their own Slack webhook URL.
"""

import httpx
from datetime import date


async def send_slack_alert(
    webhook_url: str,
    anomaly: dict,
    dashboard_url: str = "https://dbtcostradar.dev",
) -> bool:
    """
    Send a cost anomaly alert to Slack.
    
    Returns True if the message was sent successfully.
    """
    severity_emoji = {
        "critical": ":rotating_light:",
        "high": ":warning:",
        "medium": ":large_yellow_circle:",
        "low": ":information_source:",
    }

    severity = anomaly.get("severity", "medium")
    emoji = severity_emoji.get(severity, ":chart_with_upwards_trend:")
    model_name = anomaly.get("model_name", "unknown")
    actual = anomaly.get("actual_credits", 0)
    baseline = anomaly.get("baseline_credits", 0)
    deviation = anomaly.get("deviation_factor", 0)
    detected_date = anomaly.get("detected_date", date.today())
    ai_rec = anomaly.get("ai_recommendation")

    # Build the Slack message blocks
    blocks = [
        {
            "type": "header",
            "text": {
                "type": "plain_text",
                "text": f"{emoji} Cost Anomaly Detected",
            },
        },
        {
            "type": "section",
            "fields": [
                {
                    "type": "mrkdwn",
                    "text": f"*Model:*\n`{model_name}`",
                },
                {
                    "type": "mrkdwn",
                    "text": f"*Severity:*\n{severity.upper()}",
                },
                {
                    "type": "mrkdwn",
                    "text": f"*Today's Credits:*\n{actual:.6f}",
                },
                {
                    "type": "mrkdwn",
                    "text": f"*30-day Average:*\n{baseline:.6f}",
                },
                {
                    "type": "mrkdwn",
                    "text": f"*Deviation:*\n{deviation}x baseline",
                },
                {
                    "type": "mrkdwn",
                    "text": f"*Date:*\n{detected_date}",
                },
            ],
        },
    ]

    # Add AI recommendation if available
    if ai_rec:
        blocks.append({"type": "divider"})
        blocks.append({
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": f"*:brain: AI Recommendation:*\n{ai_rec[:2000]}",
            },
        })

    # Add dashboard link
    blocks.append({"type": "divider"})
    blocks.append({
        "type": "actions",
        "elements": [
            {
                "type": "button",
                "text": {
                    "type": "plain_text",
                    "text": "View in Dashboard",
                },
                "url": f"{dashboard_url}/models/{model_name}",
                "style": "primary",
            },
        ],
    })

    payload = {
        "text": f"{emoji} Cost anomaly: {model_name} is {deviation}x above baseline",
        "blocks": blocks,
    }

    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                webhook_url,
                json=payload,
                timeout=10.0,
            )
            return response.status_code == 200
    except Exception:
        return False


async def send_daily_digest(
    webhook_url: str,
    tenant_name: str,
    total_cost_today: float,
    cost_change_pct: float,
    top_models: list[dict],
    anomaly_count: int,
) -> bool:
    """
    Send a daily cost digest summary to Slack.
    """
    trend_emoji = ":arrow_up:" if cost_change_pct > 0 else ":arrow_down:"
    
    model_lines = "\n".join(
        f"• `{m['model_name']}` — {m['total_credits']:.4f} credits (${m['cost_usd']:.2f})"
        for m in top_models[:5]
    )

    blocks = [
        {
            "type": "header",
            "text": {
                "type": "plain_text",
                "text": f":bar_chart: Daily Cost Report — {tenant_name}",
            },
        },
        {
            "type": "section",
            "fields": [
                {
                    "type": "mrkdwn",
                    "text": f"*Today's Spend:*\n${total_cost_today:.2f}",
                },
                {
                    "type": "mrkdwn",
                    "text": f"*vs Yesterday:*\n{trend_emoji} {abs(cost_change_pct):.1f}%",
                },
                {
                    "type": "mrkdwn",
                    "text": f"*Open Anomalies:*\n{anomaly_count}",
                },
            ],
        },
        {"type": "divider"},
        {
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": f"*Top 5 Models by Cost:*\n{model_lines}",
            },
        },
    ]

    payload = {
        "text": f"Daily cost report: ${total_cost_today:.2f} ({trend_emoji} {abs(cost_change_pct):.1f}%)",
        "blocks": blocks,
    }

    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(webhook_url, json=payload, timeout=10.0)
            return response.status_code == 200
    except Exception:
        return False
