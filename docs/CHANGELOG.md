# Changelog

## v0.1.0 — 2026-12-05

Initial public release (hackathon: Mistral × ClickHouse "Ahead of Time", Paris).

- `aot_agent_full.py`: load / propose / approve / reject / execute / score / eval / log
- Timestral zero-shot forecasts over SANS ISC (DShield) daily attack counts
- Mistral (or Anthropic) agent prescriptions with MITRE ATT&CK verification via mitre-mcp
- Human approval gate; dry-run execution only
- Backtest harness (`eval`) + Langfuse scoring (`action_justified`, `band_coverage`)
- Datasets: ports 22/23/3389/445 + daily total, 2023-01-01 → 2026-12-04 (CC BY-NC-SA 4.0)
