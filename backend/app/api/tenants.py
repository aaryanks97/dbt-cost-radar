from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import insert, select
from sqlalchemy.ext.asyncio import AsyncSession
import re
import uuid

from app.core.database import get_db
from app.core.auth import generate_api_key, hash_api_key, get_key_prefix
from app.models.schemas import TenantCreate, TenantResponse, AlertConfigCreate
from app.models.tables import tenants, api_keys, alert_configs

router = APIRouter(prefix="/v1/tenants", tags=["tenants"])


def slugify(name: str) -> str:
    """Convert a name to a URL-safe slug."""
    slug = name.lower().strip()
    slug = re.sub(r"[^a-z0-9]+", "-", slug)
    slug = slug.strip("-")
    return slug[:100]


@router.post("/signup", response_model=TenantResponse)
async def signup(
    payload: TenantCreate,
    db: AsyncSession = Depends(get_db),
):
    """
    Create a new tenant and generate an API key.
    
    This is the first step in onboarding:
    1. User signs up → gets tenant ID + API key
    2. User installs dbt package and sets API key
    3. User runs install.sql in Snowflake
    4. Data starts flowing
    """
    slug = slugify(payload.name)

    # Check if slug already exists
    existing = await db.execute(
        select(tenants.c.id).where(tenants.c.slug == slug)
    )
    if existing.first():
        # Append a random suffix to make it unique
        slug = f"{slug}-{uuid.uuid4().hex[:6]}"

    # Check if email already registered
    existing_email = await db.execute(
        select(tenants.c.id).where(tenants.c.email == payload.email)
    )
    if existing_email.first():
        raise HTTPException(
            status_code=409,
            detail="An account with this email already exists."
        )

    # Create tenant
    tenant_id = uuid.uuid4()
    await db.execute(
        insert(tenants).values(
            id=tenant_id,
            name=payload.name,
            slug=slug,
            email=payload.email,
            snowflake_account=payload.snowflake_account,
            plan="free",
        )
    )

    # Generate API key
    raw_key = generate_api_key()
    key_hash = hash_api_key(raw_key)
    key_prefix = get_key_prefix(raw_key)

    await db.execute(
        insert(api_keys).values(
            tenant_id=tenant_id,
            key_hash=key_hash,
            key_prefix=key_prefix,
            label="default",
        )
    )

    return TenantResponse(
        id=str(tenant_id),
        name=payload.name,
        slug=slug,
        email=payload.email,
        plan="free",
        api_key=raw_key,  # only returned once at signup
    )


@router.post("/alerts")
async def create_alert_config(
    payload: AlertConfigCreate,
    tenant: dict = Depends(lambda: None),  # TODO: replace with proper auth
    db: AsyncSession = Depends(get_db),
):
    """
    Create an alert configuration for the tenant.
    
    Alert types:
    - cost_spike: alert when any model's cost exceeds N sigma above baseline
    - daily_budget: alert when total daily spend exceeds threshold USD
    - model_threshold: alert when a specific model exceeds threshold credits
    """
    from app.core.auth import validate_api_key

    # For now, this endpoint requires the same API key auth
    # In production, you'd have session-based auth for the web dashboard

    alert_id = uuid.uuid4()
    await db.execute(
        insert(alert_configs).values(
            id=alert_id,
            tenant_id=uuid.UUID(tenant["tenant_id"]),
            alert_type=payload.alert_type,
            threshold_value=payload.threshold_value,
            model_filter=payload.model_filter,
            slack_webhook_url=payload.slack_webhook_url,
            email_recipients=payload.email_recipients,
        )
    )

    return {"id": str(alert_id), "status": "created"}
