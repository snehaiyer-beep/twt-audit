# Orchestration Proposal: Ingesting the Engine's Data into TWT's Warehouse

**Goal:** make the audit continuous. Every engine recommendation lands in the warehouse next to the funnel data it was based on, so it can be checked against what happened afterwards.

## Architecture

```
Meta Ads API ──┐
Google Ads API ┼─► Airbyte/Fivetran ─► RAW (BigQuery) ─► dbt ─► STAGING ─► MARTS ─► Audit agent ─► Slack/Looker
GA4 BigQuery export ┤                                                     ▲
Catalogue + inventory (D2C DB) ┤                                           │
Engine output (recs + reasoning, JSON) ─► webhook/GCS ─► RAW.engine_recs ──┘
```

## Layers
1. **Ingest (daily, hourly for spend):** managed connectors for Meta and Google Ads; GA4 native BigQuery export; catalogue/stock via CDC or nightly dump. The engine writes each run as an immutable JSON row: `run_id, campaign_id, ts, action, reason, inputs_snapshot, model_version`.
2. **Model (dbt):** one `campaign_day` mart joining spend, platform conversions, GA4 funnel (sessions, ATC, checkout, purchase), margin and stock-days. Tests: row counts, null spend, GA4-vs-platform drift.
3. **Orchestrate (Dagster or Airflow):** DAG per run: ingest, dbt build, data-quality gate, audit agent, publish. The audit fails closed if data is stale.
4. **Audit agent:** reads the mart plus `engine_recs`; writes `audit_findings(run_id, campaign_id, rule, severity, evidence, fix)`.
5. **Close the loop:** a 7-day-later job joins recommendations to realised outcomes, giving the engine a measured hit-rate per rule.
6. **Surface:** Slack digest for the Chief of Staff (top issues, spend at risk); Looker dashboard for the D2C team.

## Key design choices
- **GA4 is the source of truth** for conversions; platform numbers are kept only to measure over-claim.
- **Immutable recommendation log** with the inputs the engine saw, so any rec is reproducible and auditable.
- **Rules plus LLM:** deterministic checks produce the numbers; Claude explains and prioritises, with traces in Langfuse.
- **Cost:** a daily run over ~100 campaigns is one small batch job plus one summary LLM call per run.

## Phase 2: market context (optional, after rollout)
TWT's own live ads and status come straight from the Meta and Google Ads APIs, so no scraping is needed. Competitor activity could later be added as an extra input: a weekly snapshot from the public Meta Ad Library and Google Ads Transparency Center (manual or via a paid ad-intelligence tool), loaded into `RAW.competitor_ads(brand, platform, creative_ref, first_seen, last_seen)`. The audit agent could then flag context such as a rival launching a large sale during a week the engine recommends scaling. Limits: these sources show creatives and run dates but not spend or results, and the Ad Library API does not return non-political commercial ads in India, so this stays an advisory signal and never a rule that overrides the engine's data.

## Rollout
Week 1: connectors and raw tables. Week 2: dbt mart and log the engine output. Week 3: audit agent in shadow mode. Week 4: review with the D2C team, then enable alerts.
