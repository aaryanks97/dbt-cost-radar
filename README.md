# dbt Cost Radar 🎯

**Pipeline-level cost attribution for dbt + Snowflake teams.**

dbt Cost Radar answers the question every data team asks but can't easily answer:
*"Which dbt model is costing us the most — and is it getting worse?"*

## The Problem

- Snowflake shows cost at the **warehouse** level, but teams need **model-level** visibility
- dbt Cloud has Cost Insights, but **dbt Core users have nothing**
- Scheduled pipelines account for ~70% of Snowflake spend, yet most teams can't attribute cost to specific models
- Cost drift happens silently — a model gets 3x more expensive over weeks and nobody notices until the bill arrives

## How It Works

```
┌──────────────────────────────────┐
│  Your Snowflake + dbt Project    │
│                                  │
│  1. Install dbt package          │
│  2. Package auto-tags queries    │
│  3. Daily Snowflake Task pushes  │
│     cost data to our API         │
└───────────────┬──────────────────┘
                │ HTTPS POST (API key)
    ┌───────────▼────────────┐
    │  dbt Cost Radar API    │
    │  (FastAPI on Railway)  │
    │  - Ingest & validate   │
    │  - Cost engine         │
    │  - Anomaly detection   │
    │  - AI recommendations  │
    └───────────┬────────────┘
                │
    ┌───────────▼────────────┐
    │  PostgreSQL (Supabase) │
    │  - Tenants & API keys  │
    │  - Model cost history  │
    │  - Alert configs       │
    └───────────┬────────────┘
                │
    ┌───────────┴────────────────────┐
    │              │                 │
┌───▼────┐  ┌─────▼──────┐  ┌──────▼──────┐
│Web App │  │Slack Alerts│  │Email Digest │
│Next.js │  │(webhook)   │  │(weekly)     │
│Vercel  │  │            │  │             │
└────────┘  └────────────┘  └─────────────┘
```

## Project Structure

```
dbt-cost-radar/
├── backend/                 # FastAPI application
│   ├── app/
│   │   ├── api/            # Route handlers
│   │   ├── core/           # Config, auth, database
│   │   ├── models/         # SQLAlchemy models
│   │   └── services/       # Business logic
│   ├── alembic/            # Database migrations
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/               # Next.js dashboard (Phase 1b)
├── dbt-package/            # dbt package users install
│   ├── macros/             # Query tagging macros
│   ├── models/             # Cost aggregation models
│   └── dbt_project.yml
├── scripts/                # Snowflake installer scripts
│   └── install.sql         # Creates scheduled task
└── docs/                   # Documentation
```

## Quick Start (for users)

```bash
# 1. Sign up at https://costreadar.dev (placeholder)
# 2. Get your API key
# 3. Add to your dbt packages.yml:
packages:
  - git: "https://github.com/YOUR_USER/dbt-cost-radar"
    revision: v0.1.0

# 4. Run the installer in Snowflake:
# Copy scripts/install.sql and run in Snowsight
# Replace YOUR_API_KEY with your key

# 5. Run dbt to start tagging queries:
dbt run

# 6. Check your dashboard — cost data appears within 24 hours
```

## Development Setup

```bash
# Backend
cd backend
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # Fill in your credentials
uvicorn app.main:app --reload

# Frontend (Phase 1b)
cd frontend
npm install
npm run dev
```

## Tech Stack

| Layer       | Technology     | Why                                      |
|-------------|---------------|------------------------------------------|
| Backend     | FastAPI        | Async, fast, Python (same as dbt ecosystem) |
| Database    | PostgreSQL     | Supabase free tier, row-level security   |
| Frontend    | Next.js        | SSR, auth, routing — production-grade    |
| Alerts      | Slack + Email  | Where engineers already live             |
| AI          | Claude API     | Query optimization recommendations       |
| Hosting     | Railway+Vercel | Deploy in minutes, free/cheap tiers      |

## Phase 1 Roadmap

- [x] Project architecture
- [x] Database schema
- [x] dbt package (query tagging + cost models)
- [x] FastAPI ingestion endpoint
- [ ] Auth (API key generation)
- [ ] Web dashboard (Next.js)
- [ ] Slack integration
- [ ] Email digests
- [ ] Claude AI recommendations
- [ ] Landing page
- [ ] Public launch

## License

MIT
