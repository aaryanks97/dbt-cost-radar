#!/usr/bin/env python3
"""
Quick local validation script.
Run this BEFORE deploying to Railway to catch issues early.

Usage:
    cd backend
    python -m scripts.validate_local
"""

import sys

def check_imports():
    """Verify all dependencies are importable."""
    print("Checking imports...")
    errors = []
    
    modules = [
        ("fastapi", "FastAPI"),
        ("uvicorn", "uvicorn"),
        ("pydantic", "Pydantic"),
        ("pydantic_settings", "Pydantic Settings"),
        ("sqlalchemy", "SQLAlchemy"),
        ("asyncpg", "asyncpg"),
        ("httpx", "httpx"),
        ("jose", "python-jose"),
        ("passlib", "passlib"),
    ]
    
    for module, name in modules:
        try:
            __import__(module)
            print(f"  ✅ {name}")
        except ImportError:
            print(f"  ❌ {name} — run: pip install {module}")
            errors.append(name)
    
    return len(errors) == 0


def check_app_loads():
    """Verify the FastAPI app loads without errors."""
    print("\nChecking app loads...")
    try:
        from app.main import app
        print(f"  ✅ App loaded: {app.title} v{app.version}")
        
        routes = [r.path for r in app.routes if hasattr(r, 'path')]
        print(f"  ✅ Routes registered: {len(routes)}")
        
        expected_routes = ['/health', '/v1/ingest', '/v1/dashboard/overview', '/v1/tenants/signup']
        for route in expected_routes:
            if route in routes:
                print(f"    ✅ {route}")
            else:
                print(f"    ❌ Missing: {route}")
                return False
        
        return True
    except Exception as e:
        print(f"  ❌ Failed: {e}")
        return False


def check_schemas():
    """Verify Pydantic schemas validate correctly."""
    print("\nChecking schemas...")
    try:
        from app.models.schemas import IngestPayload, ModelCostRecord, TenantCreate
        
        # Test IngestPayload
        payload = IngestPayload(
            exported_at="2026-04-24T06:00:00",
            price_per_credit=3.0,
            model_costs=[
                ModelCostRecord(
                    model_name="stg_orders",
                    run_date="2026-04-23",
                    total_credits=0.005,
                    total_executions=3,
                )
            ]
        )
        print(f"  ✅ IngestPayload validates ({len(payload.model_costs)} models)")
        
        # Test TenantCreate
        tenant = TenantCreate(name="Test", email="test@example.com")
        print(f"  ✅ TenantCreate validates")
        
        return True
    except Exception as e:
        print(f"  ❌ Failed: {e}")
        return False


def check_auth():
    """Verify API key generation works."""
    print("\nChecking auth...")
    try:
        from app.core.auth import generate_api_key, hash_api_key, get_key_prefix
        
        key = generate_api_key()
        assert key.startswith("dcr_"), f"Key should start with dcr_, got: {key[:10]}"
        assert len(key) == 36, f"Key should be 36 chars, got: {len(key)}"
        
        hashed = hash_api_key(key)
        assert len(hashed) == 64, f"Hash should be 64 chars (SHA-256), got: {len(hashed)}"
        
        prefix = get_key_prefix(key)
        assert len(prefix) == 12, f"Prefix should be 12 chars, got: {len(prefix)}"
        
        # Same key should produce same hash
        assert hash_api_key(key) == hashed, "Hash should be deterministic"
        
        # Different keys should produce different hashes
        key2 = generate_api_key()
        assert hash_api_key(key2) != hashed, "Different keys should have different hashes"
        
        print(f"  ✅ Key generation works (sample: {prefix}...)")
        print(f"  ✅ Hashing is deterministic")
        print(f"  ✅ Keys are unique")
        
        return True
    except Exception as e:
        print(f"  ❌ Failed: {e}")
        return False


def check_endpoints():
    """Test endpoints without a database."""
    print("\nChecking endpoints (no DB)...")
    try:
        from fastapi.testclient import TestClient
        from app.main import app
        
        client = TestClient(app)
        
        # Health check
        r = client.get("/health")
        assert r.status_code == 200
        print(f"  ✅ GET /health → {r.status_code}")
        
        # Root
        r = client.get("/")
        assert r.status_code == 200
        data = r.json()
        assert "app" in data
        print(f"  ✅ GET / → {r.status_code} ({data['app']})")
        
        # Ingest without auth should be 401/403
        r = client.post("/v1/ingest", json={"exported_at": "test"})
        assert r.status_code in (401, 403)
        print(f"  ✅ POST /v1/ingest (no auth) → {r.status_code} (correctly blocked)")
        
        # Dashboard without auth
        r = client.get("/v1/dashboard/overview")
        assert r.status_code in (401, 403)
        print(f"  ✅ GET /v1/dashboard/overview (no auth) → {r.status_code} (correctly blocked)")
        
        # OpenAPI docs
        r = client.get("/openapi.json")
        assert r.status_code == 200
        schema = r.json()
        print(f"  ✅ OpenAPI schema has {len(schema.get('paths', {}))} paths")
        
        return True
    except Exception as e:
        print(f"  ❌ Failed: {e}")
        return False


def main():
    print("=" * 50)
    print("dbt Cost Radar — Local Validation")
    print("=" * 50)
    
    results = []
    results.append(("Imports", check_imports()))
    results.append(("App loads", check_app_loads()))
    results.append(("Schemas", check_schemas()))
    results.append(("Auth", check_auth()))
    results.append(("Endpoints", check_endpoints()))
    
    print("\n" + "=" * 50)
    print("RESULTS")
    print("=" * 50)
    
    all_passed = True
    for name, passed in results:
        status = "✅ PASS" if passed else "❌ FAIL"
        print(f"  {status}: {name}")
        if not passed:
            all_passed = False
    
    if all_passed:
        print("\n🎉 All checks passed! Ready to deploy.")
    else:
        print("\n⚠️  Some checks failed. Fix the issues above before deploying.")
    
    sys.exit(0 if all_passed else 1)


if __name__ == "__main__":
    main()
