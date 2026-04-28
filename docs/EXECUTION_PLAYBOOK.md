# dbt Cost Radar — Execution Playbook

Your week-by-week guide to going from this scaffold to a live product with real users.

---

## Week 1: Get data flowing (Backend + dbt package)

**Goal:** Your own Snowflake data appears in your PostgreSQL database.

### Day 1-2: Infrastructure setup
- [ ] Create a Supabase project (free tier) → get your PostgreSQL connection string
- [ ] Run `backend/schema.sql` against your Supabase database
- [ ] Create a Railway project → connect your GitHub repo → deploy the backend
- [ ] Set environment variables on Railway from `.env.example`
- [ ] Verify: hit `https://your-app.railway.app/health` and see `{"status": "healthy"}`

### Day 3-4: dbt package → your Snowflake
- [ ] Add the `dbt-package/` folder to your own dbt project (or reference via git)
- [ ] Add to your `dbt_project.yml`:
  ```yaml
  query-tag: "{{ dbt_cost_radar.get_cost_radar_query_tag() }}"
  ```
- [ ] Run `dbt run --select dbt_cost_radar` to materialize the cost models
- [ ] Check: query `stg_model_cost_attribution` in Snowflake — you should see rows

### Day 5: Snowflake → your API
- [ ] Sign up via the `/v1/tenants/signup` endpoint to get your API key
- [ ] Customize `scripts/install.sql` with your API key and database names
- [ ] Run `install.sql` in Snowsight
- [ ] Execute the task manually: `EXECUTE TASK COST_RADAR_DAILY_EXPORT;`
- [ ] Check: query your Supabase `model_cost_history` table — rows should appear

### Day 6-7: Validate the data
- [ ] Compare credits in your database vs what Snowsight shows
- [ ] Fix any discrepancies in the dbt model SQL
- [ ] Run the anomaly detection service manually against your data
- [ ] Commit everything to GitHub

**Milestone:** End-to-end data pipeline working. Snowflake → dbt models → API → PostgreSQL.

---

## Week 2: Web dashboard MVP

**Goal:** A basic but functional dashboard you can look at.

### Day 1: Next.js setup
- [ ] `npx create-next-app@latest frontend --typescript --tailwind --app`
- [ ] Install: `npm install recharts @tanstack/react-query`
- [ ] Set up API client utility that calls your Railway backend
- [ ] Add basic auth (store API key in localStorage for now — proper auth later)

### Day 2-3: Dashboard overview page
- [ ] Total cost (7 days) with comparison to prior 7 days
- [ ] Top 10 models table sorted by cost
- [ ] Daily cost trend line chart (last 30 days)
- [ ] Warehouse utilization percentage

### Day 4-5: Model detail page
- [ ] `/models/[model_name]` route
- [ ] Cost trend chart for the specific model
- [ ] Execution count trend
- [ ] Bytes scanned / spilled metrics
- [ ] Anomaly history for this model

### Day 6: Deploy
- [ ] Push frontend to Vercel (connect GitHub repo, auto-deploys)
- [ ] Set environment variable: `NEXT_PUBLIC_API_URL=https://your-app.railway.app`
- [ ] Verify: open the Vercel URL and see your actual cost data

### Day 7: Polish
- [ ] Loading states, error states, empty states
- [ ] Responsive layout (works on tablet/laptop)
- [ ] Favicon, page titles, meta tags

**Milestone:** You can open a URL and see your dbt model costs with trends.

---

## Week 3: Alerts + AI recommendations

**Goal:** Get notified when something goes wrong, with actionable suggestions.

### Day 1-2: Slack integration
- [ ] Create a Slack app in your workspace → get incoming webhook URL
- [ ] Build the alert config UI (simple form: webhook URL + threshold)
- [ ] Wire up anomaly detection → Slack notification
- [ ] Test: manually trigger an anomaly and verify Slack message appears

### Day 3-4: Claude AI recommendations
- [ ] Get an Anthropic API key
- [ ] Wire up `anomaly_detection.py` → `get_ai_recommendation()`
- [ ] Display recommendations on the anomaly detail page
- [ ] Test with real anomalies from your data

### Day 5: Email digest
- [ ] Sign up for Resend (free tier: 3K emails/month)
- [ ] Build weekly digest email template (HTML)
- [ ] Schedule it: every Monday morning
- [ ] Test: send yourself a digest

### Day 6-7: Background jobs
- [ ] Set up APScheduler or a simple cron job on Railway
- [ ] Daily: run anomaly detection for all tenants
- [ ] Daily: send Slack alerts for new anomalies
- [ ] Weekly: send email digests
- [ ] Monitor: check logs that jobs are running

**Milestone:** You receive a Slack alert about a real cost spike with an AI recommendation.

---

## Week 4: Onboarding + landing page

**Goal:** Someone who isn't you can sign up and start using it.

### Day 1-2: Onboarding flow
- [ ] Sign-up page (name, email, Snowflake account)
- [ ] "Your API key" page with copy button
- [ ] Step-by-step installation guide with code blocks
- [ ] "Waiting for data..." page that polls until first ingestion arrives

### Day 3-4: Landing page
- [ ] Build at `/` — hero section explaining the value prop
- [ ] "How it works" section with 3 steps
- [ ] Pricing section (Free: 1 project, 50 models | Pro: unlimited)
- [ ] CTA: "Get started free"
- [ ] Deploy to Vercel

### Day 5: Documentation
- [ ] Write a proper README for the dbt package
- [ ] Installation guide with screenshots
- [ ] FAQ: "What permissions does this need?", "What data do you store?"
- [ ] Troubleshooting guide

### Day 6-7: User testing
- [ ] Ask 2-3 colleagues to try the onboarding flow
- [ ] Watch them struggle (they will) and take notes
- [ ] Fix the top 3 friction points

**Milestone:** A non-you human successfully installs and sees their data.

---

## Week 5-6: Beta launch

**Goal:** 10 external users.

### Distribution channels (do ALL of these):
- [ ] **dbt Slack** (#show-and-tell): "I built an open-source cost attribution tool for dbt Core + Snowflake"
- [ ] **Reddit r/dataengineering**: Post with a genuine story about why you built it
- [ ] **LinkedIn**: "Building in public" post — share the problem, your solution, and ask for beta testers
- [ ] **Locally Optimistic Slack**: Data community, very receptive to tools
- [ ] **Hacker News** (Show HN): If the landing page is clean and the tool is genuinely useful

### What to track:
- [ ] PostHog analytics: sign-ups, first data ingestion, dashboard views
- [ ] Sentry: errors in production
- [ ] Simple feedback form on the dashboard

### Iterate:
- [ ] Check PostHog daily: where do people drop off?
- [ ] Reply to every piece of feedback within 24 hours
- [ ] Ship improvements every 2-3 days

**Milestone:** 10+ organizations sending data to your platform.

---

## Week 7-8: Harden + monetize (optional)

### Production hardening:
- [ ] Rate limiting on API endpoints
- [ ] Proper session-based auth for the web dashboard (NextAuth.js)
- [ ] Input validation hardening
- [ ] Database backups (Supabase handles this, but verify)
- [ ] Uptime monitoring (UptimeRobot free tier)

### Monetization (if you want to):
- [ ] Stripe integration
- [ ] Free tier: 1 project, 50 models, 7-day history
- [ ] Pro tier ($29/mo): unlimited projects, 90-day history, AI recommendations
- [ ] Billing page in the dashboard

---

## Key decisions log

Track every significant decision here so you remember WHY you made it:

| Date | Decision | Why | Trade-off |
|------|----------|-----|-----------|
| | FastAPI over Django | Async-native, lightweight, Python ecosystem matches dbt | Less batteries-included than Django |
| | Webhook push over direct Snowflake connection | Zero-trust, no credentials to manage, lower friction | Delayed data (daily vs real-time) |
| | PostgreSQL over Snowflake for storage | Free tier available, simpler for OLTP workload | Can't handle massive query volumes |
| | Railway over AWS | Deploy in 5 minutes vs 5 hours | Less control, higher per-unit cost at scale |
