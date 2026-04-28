# Week 1 Setup Guide — Exact Steps

This guide assumes you have: Python 3.11+, Git, a Snowflake account, and a browser.

---

## Day 1: Create accounts (30 minutes)

### 1. Supabase (free database)

1. Go to https://supabase.com → Sign up with GitHub
2. Click "New Project"
   - Name: `dbt-cost-radar`
   - Database password: generate a strong one → **save it**
   - Region: closest to you (Mumbai for India)
3. Wait ~2 minutes for provisioning
4. Go to **Settings → Database → Connection string**
5. Copy the **URI** tab connection string. It looks like:
   ```
   postgresql://postgres.[project-ref]:[password]@aws-0-ap-south-1.pooler.supabase.com:6543/postgres
   ```
6. **Important:** Change `postgresql://` to `postgresql+asyncpg://` for our app:
   ```
   postgresql+asyncpg://postgres.[project-ref]:[password]@aws-0-ap-south-1.pooler.supabase.com:6543/postgres
   ```
7. Go to **SQL Editor** in Supabase dashboard
8. Paste the entire contents of `backend/schema.sql` and click **Run**
9. You should see all tables created in the **Table Editor** tab

### 2. Railway (free backend hosting)

1. Go to https://railway.app → Sign up with GitHub
2. Click "New Project" → "Deploy from GitHub repo"
3. Connect your GitHub repo (you'll push code in step 3 below)
4. Railway will auto-detect the Dockerfile
5. **Don't deploy yet** — we'll configure env vars first

### 3. Push code to GitHub

```bash
# Extract the project
tar -xzf dbt-cost-radar.tar.gz
cd dbt-cost-radar

# Initialize git
git init
git add .
git commit -m "Initial scaffold - dbt Cost Radar"

# Create repo on GitHub (or use gh cli)
# Go to github.com → New repository → "dbt-cost-radar" → Create
git remote add origin https://github.com/YOUR_USERNAME/dbt-cost-radar.git
git branch -M main
git push -u origin main
```

---

## Day 2: Deploy the backend (1 hour)

### 1. Configure Railway

In Railway dashboard → your project → Variables tab, add:

```
DATABASE_URL=postgresql+asyncpg://postgres.[your-ref]:[password]@aws-0-ap-south-1.pooler.supabase.com:6543/postgres
API_KEY_SALT=<run: python -c "import secrets; print(secrets.token_hex(32))">
ANTHROPIC_API_KEY=<your key, or leave empty for now>
RESEND_API_KEY=<leave empty for now>
DEBUG=false
PORT=8000
```

In Railway → Settings:
- Root directory: `backend`
- Build command: (leave default, Dockerfile handles it)

Click **Deploy**. Wait 2-3 minutes.

### 2. Verify deployment

```bash
# Replace with your Railway URL
export API_URL="https://your-app.up.railway.app"

# Health check
curl $API_URL/health
# Expected: {"status":"healthy"}

# Check API docs
# Open in browser: $API_URL/docs
```

### 3. Create your first tenant (get API key)

```bash
curl -X POST "$API_URL/v1/tenants/signup" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "My Team",
    "email": "your.email@company.com",
    "snowflake_account": "ZHTABME-NV77181"
  }'
```

Response:
```json
{
  "id": "uuid-here",
  "name": "My Team",
  "slug": "my-team",
  "email": "your.email@company.com",
  "plan": "free",
  "api_key": "dcr_abc123..."  ← SAVE THIS. Only shown once.
}
```

### 4. Test the ingestion endpoint

```bash
export API_KEY="dcr_abc123..."  # your key from above

curl -X POST "$API_URL/v1/ingest" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $API_KEY" \
  -d '{
    "exported_at": "2026-04-24T06:00:00",
    "price_per_credit": 3.0,
    "project_name": "test_project",
    "model_costs": [
      {
        "model_name": "stg_orders",
        "run_date": "2026-04-23",
        "total_credits": 0.005,
        "estimated_cost_usd": 0.015,
        "total_executions": 3,
        "avg_credits_per_run": 0.00167,
        "avg_execution_time_ms": 2500,
        "max_execution_time_ms": 4200,
        "total_bytes_scanned": 104857600,
        "total_bytes_spilled": 0,
        "total_rows_produced": 50000,
        "warehouse_name": "TRANSFORM_WH",
        "warehouse_size": "X-Small"
      }
    ],
    "warehouse_summary": []
  }'
```

Expected: `{"status":"success","models_ingested":1,...}`

Then check Supabase → Table Editor → `model_cost_history` → you should see the row.

---

## Day 3-4: Install dbt package in your project

### 1. Copy the dbt package

Copy the `dbt-package/` folder contents into your dbt project:

```bash
# Option A: Copy directly (if dbt project is local)
cp -r dbt-cost-radar/dbt-package/ ~/your-dbt-project/dbt_packages/dbt_cost_radar/

# Option B: Reference via packages.yml (once published to GitHub)
# In your dbt project's packages.yml:
packages:
  - git: "https://github.com/YOUR_USER/dbt-cost-radar.git"
    subdirectory: "dbt-package"
    revision: main
```

### 2. Configure query tagging

Add to your `dbt_project.yml`:

```yaml
# At the top level
query-tag: "{{ dbt_cost_radar.get_cost_radar_query_tag() }}"

# In the vars section
vars:
  cost_radar_api_key: "dcr_abc123..."  # your API key
  cost_radar_lookback_days: 7
  cost_radar_price_per_credit: 3.00    # your Snowflake credit price
```

### 3. Run the cost radar models

```bash
# Install the package
dbt deps

# Run just the cost radar models
dbt run --select dbt_cost_radar

# Check the results
# In Snowsight, query:
SELECT * FROM YOUR_DB.COST_RADAR.stg_model_cost_attribution 
ORDER BY total_credits DESC 
LIMIT 20;
```

### 4. Run your normal dbt project (now with tagging)

```bash
# Every dbt run now auto-tags queries
dbt run
```

After this runs, wait 2-3 hours for `QUERY_ATTRIBUTION_HISTORY` to populate (Snowflake has up to 8-hour latency on this view), then run the cost radar models again:

```bash
dbt run --select dbt_cost_radar
```

---

## Day 5: Set up the Snowflake scheduled Task

### 1. Customize the installer

Open `scripts/install.sql` and update these variables at the top:

```sql
SET api_key = 'dcr_abc123...';  -- your API key
SET api_endpoint = 'https://your-app.up.railway.app/v1/ingest';  -- your Railway URL
SET cost_radar_database = 'ANALYTICS';     -- where dbt materializes models
SET cost_radar_schema = 'COST_RADAR';      -- schema from dbt package
SET scheduler_warehouse = 'TRANSFORM_WH';  -- any XS warehouse
SET price_per_credit = 3.00;
```

### 2. Run in Snowsight

1. Open Snowsight → Worksheets → New Worksheet
2. Paste the entire `install.sql`
3. Select All → Run
4. You should see: "dbt Cost Radar installed successfully! ✅"

### 3. Test it manually

```sql
EXECUTE TASK COST_RADAR_DAILY_EXPORT;

-- Check if it worked (wait 30 seconds):
SELECT *
FROM TABLE(INFORMATION_SCHEMA.TASK_HISTORY())
WHERE NAME = 'COST_RADAR_DAILY_EXPORT'
ORDER BY SCHEDULED_TIME DESC
LIMIT 5;
```

### 4. Verify data arrived

Check Supabase → Table Editor → `model_cost_history`:
- You should see rows with real model names from your dbt project
- `ingestion_log` table should have a "success" entry

---

## Day 6-7: Validate and fix

### Validation checklist

| Check | How | Expected |
|-------|-----|----------|
| API is live | `curl $API_URL/health` | `{"status":"healthy"}` |
| Signup works | `curl POST /v1/tenants/signup` | Returns API key |
| Ingest works | `curl POST /v1/ingest` with auth | `status: success` |
| dbt models run | `dbt run --select dbt_cost_radar` | No errors |
| Query tags applied | Check QUERY_HISTORY in Snowflake for `dbt_cost_radar` tags | JSON tags visible |
| Task runs | `EXECUTE TASK COST_RADAR_DAILY_EXPORT` | Success status |
| Data in Supabase | Check `model_cost_history` table | Real model data |
| Dashboard API works | `curl GET /v1/dashboard/overview` with auth | Returns cost summary |

### Common issues and fixes

**"No rows in stg_model_cost_attribution"**
→ QUERY_ATTRIBUTION_HISTORY has up to 8-hour latency. Run `dbt run` → wait 8 hours → run cost radar models again.

**"Task fails with network error"**
→ The External Access Integration needs SYSADMIN or higher. Check the network rule allows egress to your Railway domain.

**"Credits show as 0"**  
→ Very short queries (<100ms) aren't included in QUERY_ATTRIBUTION_HISTORY. This is a Snowflake limitation. You'll still see execution counts and bytes scanned.

**"Signup returns 500"**
→ Check Railway logs. Usually a database connection issue — verify DATABASE_URL in Railway env vars.

---

## Week 1 complete! 🎉

By the end of this week you should have:
- ✅ A live API on Railway accepting cost data
- ✅ A PostgreSQL database on Supabase storing your model costs
- ✅ A dbt package tagging every query in your project
- ✅ A Snowflake Task pushing data daily
- ✅ End-to-end data flow verified

**Next: Week 2 → Build the Next.js dashboard**
