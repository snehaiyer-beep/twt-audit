# TWT Campaign Engine Audit (Mesa AI Lab prototype)

An AI audit agent that checks a campaign recommendation engine's advice against funnel data, finds where it falls short and why, and turns the findings into prioritised, approvable improvements.

**Live demo:** https://twt-audit.vercel.app
**Code:** https://github.com/snehaiyer-beep/twt-audit
**Data:** fully synthetic, modelled on a D2C food brand's Meta, Google, GA4, Shopify and inventory data. No real TWT data was used. Rupee figures are 28-day and modelled.

## What it does
- 11 synthetic campaigns, each with an engine recommendation (scale / keep / pause), 8 of them deliberately flawed.
- 8 threshold rules (attribution over-claim, checkout leak, stock-out, negative contribution margin, ad fatigue, brand cannibalisation, premature pause, missed winner) plus an upside rule.
- An LLM reviews every campaign independently; its view is reconciled with the rules into one status: **Override**, **Partial Override** or **Agree**, with confidence, P1/P2 priority and an approval tier.
- Rupee impact: spend exposed, contribution leakage prevented, incremental contribution unlocked.
- Tabs for warehouse orchestration (sources, cadence, join keys, data-quality checks, audit log) and guardrails (stale-feed fallback, net-of-discount margin, approval tiers).
- Step 2 tracker (Proposed / Agreed / Implemented) and a WhatsApp share button.

## Run it
```
python audit.py
```
Python 3 standard library only. Writes `out/report.html` and `out/audit_report.md`.

The LLM review is optional. Set `ANTHROPIC_API_KEY` (Claude) or `GEMINI_API_KEY` (Gemini) in your environment to enable it; without a key the rule-based audit still runs. Keys are read from the environment only and never stored.

`send_report.py` emails the summary through Resend. It is a dry run unless you pass `--send --to <address>`, and nothing is scheduled.

## Files
- `audit.py`: data, rules, LLM review, unified verdict, report generator
- `orchestration_proposal.md`: how to ingest the engine's data into TWT's warehouse
- `out/report.html`, `out/audit_report.md`: sample output
- `send_report.py`: optional email via Resend

## Caveat
The backtest (8/8 planted flaws caught, 0 false positives) checks the agent against flaws planted in synthetic data. It is a sanity check, not proof of real-world accuracy.
