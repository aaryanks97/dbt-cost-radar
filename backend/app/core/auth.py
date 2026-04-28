import hashlib
import secrets
from fastapi import HTTPException, Security, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from datetime import datetime, timezone

from app.core.database import get_db
from app.core.config import get_settings

security = HTTPBearer()
settings = get_settings()

# API key format: dcr_XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX (36 chars total)
API_KEY_PREFIX = "dcr_"


def generate_api_key() -> str:
    """Generate a new API key."""
    random_part = secrets.token_hex(16)  # 32 hex chars
    return f"{API_KEY_PREFIX}{random_part}"


def hash_api_key(key: str) -> str:
    """Hash an API key for storage."""
    return hashlib.sha256(
        f"{settings.api_key_salt}{key}".encode()
    ).hexdigest()


def get_key_prefix(key: str) -> str:
    """Get the display prefix of an API key (for identification)."""
    return key[:12]


async def validate_api_key(
    credentials: HTTPAuthorizationCredentials = Security(security),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Validate the API key from the Authorization header.
    Returns tenant info if valid.
    """
    token = credentials.credentials
    key_hash = hash_api_key(token)

    # Query for the API key
    from app.models.tables import api_keys, tenants

    query = (
        select(
            api_keys.c.id.label("key_id"),
            api_keys.c.tenant_id,
            api_keys.c.is_active,
            tenants.c.id.label("tenant_id"),
            tenants.c.name.label("tenant_name"),
            tenants.c.slug.label("tenant_slug"),
            tenants.c.plan,
        )
        .join(tenants, api_keys.c.tenant_id == tenants.c.id)
        .where(api_keys.c.key_hash == key_hash)
    )

    result = await db.execute(query)
    row = result.first()

    if not row:
        raise HTTPException(status_code=401, detail="Invalid API key")

    if not row.is_active:
        raise HTTPException(status_code=403, detail="API key is deactivated")

    # Update last_used_at
    await db.execute(
        update(api_keys)
        .where(api_keys.c.key_hash == key_hash)
        .values(last_used_at=datetime.now(timezone.utc))
    )

    return {
        "key_id": str(row.key_id),
        "tenant_id": str(row.tenant_id),
        "tenant_name": row.tenant_name,
        "tenant_slug": row.tenant_slug,
        "plan": row.plan,
    }
