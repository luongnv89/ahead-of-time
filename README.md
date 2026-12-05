# ahead-of-time

**Forecast botnet activity, then prescribe the operator action — with a human in the loop.**

[![License](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)

- **Langfuse project (all traces + evals):** https://cloud.langfuse.com/project/cmxaef8ve00uqad0e0djqrugj
- **Landing page:** https://luongnv.com/ahead-of-time/
- **Operator dashboard:** `dashboard/server.py` (guided runs with live step progress + dataflow)

Built for the **Ahead of Time** hackathon (Mistral × ClickHouse, Paris, Dec 5 2026). A small
**agent team** forecasts internet scan/botnet activity with **Timestral** (zero-shot), assembles
**context** (MITRE ATT&CK via mitre-mcp, geo/ASN of top source IPs, SQL intensity signals), and a
**decider** turns it all into an operator prescription — or **stops and asks** a human when the
signal is ambiguous. **Mistral Large 4** orchestrates the run. Every forecast, every agent step
and every decision is traced in **Langfuse**; all data lives in **ClickHouse**.

## Architecture (multi-agent)

```
                       ORCHESTRATOR (Mistral Large 4)
                       plans the run, logs each step
                                |
        +-----------------------+-----------------------+
        |                       |                       |
   FORECASTER                CONTEXT                 DECIDER
   Timestral forecast      ATT&CK (mitre-mcp)      prescription with
   over ClickHouse SQL     geo/ASN of top sources    uncertainty, or
   (aot.forecasts log)     intensity ratio (SQL)     ask_human
        |                       |                       |
        +-----------+-----------+-----------------------+
                    |             guardrail (deterministic:
                    |             every ATT&CK ID re-verified
                    |             through mitre-mcp)
                    v
        pending proposal  ->  human approve / reject  ->  dry run
                    |
                    v
        score (Langfuse: action_justified, band_coverage)
```

- **21 service series** (ports 21–27017, ~1,434 days each) — SQL does the aggregation.
- **`ask_human` is a first-class action**: when the forecast sits near the threshold or signals
  disagree, the decider stops and asks a specific question instead of guessing.
- **Every forecast is logged** (`aot.forecasts`: when, which model, horizon, band) — ground rule 1.
- **Nothing executes**: `execute` is a dry run; a human must retype `approve <id>`.
- **Cost per run** is tracked: every proposal payload records `tokens` (input/output) and the
  Langfuse generations carry usage details — measured ~2–7k input + 1.6–2.7k output tokens per
  full agent run on Mistral Large 4.

## What it does

1. **Load** SANS ISC (DShield) daily attack counts for 21 ports into ClickHouse (`chdb`, embedded).
2. **Intel** (optional) — cache DShield notable-IP labels (~390k) and per-IP geo/ASN for context.
3. **Propose** — orchestrator plans, forecaster forecasts, context agent assembles evidence,
   decider prescribes. Guardrail re-verifies every ATT&CK ID (invalid IDs make the proposal invalid).
4. **Approve / reject / answer** — interactive only; you retype `approve <id>`. If the decider
   asked a question, `answer <id> --by you --text "..."` records the operator's reply.
5. **Execute** — dry run only. Nothing touches the real world.
6. **Score** — once a week of actuals exists, `score` checks whether the action was justified
   and pushes Langfuse scores (`action_justified`, `band_coverage`).
7. **Eval** — replay many dates, print the hit rate; `--repeat 5` reports consistency.
8. **Holdout** — `eval --holdout` mirrors the jury's hidden holdout: forecast the last 30 days
   the model never saw, report MAE / MAPE / band coverage honestly.

## Quick start (< 5 min)

```bash
git clone https://github.com/luongnv89/ahead-of-time.git && cd ahead-of-time
python3.14 -m venv .venv && source .venv/bin/activate
pip install mistralai langfuse chdb torch timestral pandas mcp anthropic mitre-mcp
cp .env.example .env    # add MISTRAL_API_KEY, LANGFUSE_* keys; never commit .env
bash scripts/fetch_isc.sh        # pull 20 ports from the ISC API (~1 min)
python aot_agent_full.py load
python aot_agent_full.py intel --no-geo   # cache DShield notable-IP labels
python aot_agent_full.py propose --port 23 --offline    # plumbing test, no LLM needed
python aot_agent_full.py propose --port 23              # the real agent
```

Optional ATT&CK verification (used by `propose`): run `mitre-mcp --http --port 8000` in a
second terminal (first run downloads the ATT&CK cache).

## Usage example

```bash
# Replay a past day: forecast only sees data before that date
python aot_agent_full.py propose --port 23 --as-of 2026-09-08

# Human decides (interactive; retype "approve <id>")
python aot_agent_full.py approve <id> --by your-name

# If the decider stopped and asked a question:
python aot_agent_full.py answer <id> --by your-name --text "hold one more day"

# Dry run, then score against what actually happened
python aot_agent_full.py execute <id>
python aot_agent_full.py score <id>

# Backtest over a window
python aot_agent_full.py eval --port 23 --from 2026-08-24 --to 2026-11-23 --every 7

# Jury-style holdout: unseen window, honest error
python aot_agent_full.py eval --port 23 --holdout --days 30
```

## Measured backtest

**Holdout** (`eval --port 23 --holdout --days 30` — 30 as-of dates 2026-10-30 → 2026-11-28,
each forecast sees only data before its as-of; Timestral, no LLM; every forecast logged in
`aot.forecasts` with model + timestamp):

- **Mean MAE 346,855 reports/day · mean MAPE 35.4% · band coverage 77%** (p10–p90, target 80%).
- Honest misses: the 9–15 Nov scan wave (peak 3.75M) was under-forecast (MAPE 46–53% on those
  dates) — reported, not hidden. Quiet weeks are tight (MAPE 8–25%).

Weekly replay (`eval --port 23 --from 2026-08-24 --to 2026-11-23 --every 7 --offline`, 14 dates):

- Fixed rule ("escalate if forecast p90 > 1.5 × last week's average"): **justified 7/14**.
- Forecast band covered 70% of actual days on these volatile weeks.
- Demo replay: 8 Sep 2026 — the week before a scan wave; actual peak 805,788 vs a 514,846
  weekly average.

Live scored eval with Mistral Large 4 (`eval --port 23 --from 2026-11-05 --to 2026-11-19`):

- **2/3 justified**, each with a Langfuse `action_justified` + `band_coverage` score and tokens
  logged (~2–6k input / 1.6–3.4k output per run). Window band coverage 76%.
- 5 Nov: `raise_alert_level` → week elevated (peak 846k vs 643k base), band 100% — caught.
- 12 Nov: decider **stopped and asked** (p90 1.57× but latest actual 0.8×) — the week then spiked
  to 3.75M. **Honest miss**: on this spike week asking cost us the escalation. Reported, not hidden.
- 19 Nov: decider asked again (is the elevated tail residual noise from the 15 Nov spike?) — week
  stayed normal; asking was correct.

## Project structure

```
aot_agent_full.py    # the only entry point: load/intel/propose/approve/reject/answer/execute/score/eval/log
scripts/fetch_isc.sh # pull 20 ports of daily counts from the ISC API
datasets/            # SANS ISC daily counts (21 ports + total), 2023-01-01 → 2026-12-04
docs/                # changelog, readiness checklist
AGENTS.md            # agent instructions: commands, constraints, done-when
```

`aot.chdb/` (local ClickHouse store) is regenerable via `load` + `intel` and gitignored.

## Data & licenses

- Attack data: SANS ISC / DShield, `https://isc.sans.edu/api/porthistory/<port>` — CC BY-NC-SA 4.0.
- Context data: SANS ISC intelfeed (notable IPs) and `/api/ip/<ip>` (geo/ASN) — CC BY-NC-SA 4.0.
- Code: Apache-2.0 (see [LICENSE](LICENSE)).
- Models: Timestral weights (Mistral) and LLM usage are subject to their own terms.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Security issues: [SECURITY.md](SECURITY.md).
Code of conduct: [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

## Acknowledgments

Built at the Ahead of Time hackathon by Mistral, ClickHouse, Langfuse and LibreChat
(partners); data courtesy of SANS Internet Storm Center / DShield.