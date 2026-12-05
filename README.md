# ahead-of-time

**Forecast botnet activity, then prescribe the operator action — with a human in the loop.**

[![License](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)

Built for the **Ahead of Time** hackathon (Mistral × ClickHouse, Paris, Dec 5 2026). One agent
forecasts internet scan/botnet activity with **Timestral** (zero-shot, straight from data),
**Mistral Large 4** turns the forecast into an operator prescription (geo/ASN block review,
ATT&CK-mapped), and **a human approves** before anything happens. Every forecast and agent run
is traced in **Langfuse**; data lives in **ClickHouse**.

## What it does

1. **Load** SANS ISC (DShield) daily attack counts into ClickHouse (`chdb`, embedded).
2. **Propose** — Timestral forecasts the next week with quantile bands; the agent checks MITRE
   ATT&CK IDs live via mitre-mcp (invalid IDs make the proposal invalid) and writes a
   prescription: the action, its uncertainty, and the evidence.
3. **Approve / reject** — interactive only; you retype `approve <id>`. There is no auto-approve.
4. **Execute** — dry run only. Nothing touches the real world.
5. **Score** — once a week of actuals exists, `score` checks whether the action was justified
   and pushes Langfuse scores (`action_justified`, `band_coverage`).
6. **Eval** — replay many dates, print the hit rate; `--repeat 5` reports consistency.

## Quick start (< 5 min)

```bash
git clone https://github.com/luongnv89/ahead-of-time.git && cd ahead-of-time
python3.14 -m venv .venv && source .venv/bin/activate
pip install mistralai langfuse chdb torch timestral pandas mcp
cp .env.example .env    # add MISTRAL_API_KEY, LANGFUSE_* keys; never commit .env
python aot_agent_full.py load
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

# Dry run, then score against what actually happened
python aot_agent_full.py execute <id>
python aot_agent_full.py score <id>

# Backtest over a window
python aot_agent_full.py eval --port 23 --from 2026-08-24 --to 2026-11-23 --every 7
```

## Measured backtest (baseline to beat)

`eval --port 23 --from 2026-08-24 --to 2026-11-23 --every 7 --offline` (14 weekly dates,
~40 s on CPU, real data):

- Fixed rule ("escalate if forecast p90 > 1.5 × last week's average"): **justified 7/14**.
- Forecast band covered 70% of actual days on these volatile weeks.
- Demo replay: 8 Sep 2026 — the week before a scan wave; actual peak 805,788 vs a 514,846
  weekly average.

## Project structure

```
aot_agent_full.py    # the only entry point: load/propose/approve/reject/execute/score/eval/log
datasets/            # SANS ISC daily counts, ports 22/23/3389/445 + total, 2023-01-01 → 2026-12-04
docs/                # changelog, readiness checklist
AGENTS.md            # agent instructions: commands, constraints, done-when
```

`aot.chdb/` (local ClickHouse store) is regenerable via `load` and gitignored.

## Data & licenses

- Attack data: SANS ISC / DShield, `https://isc.sans.edu/api/porthistory/<port>` — CC BY-NC-SA 4.0.
- Code: Apache-2.0 (see [LICENSE](LICENSE)).
- Models: Timestral weights (Mistral) and LLM usage are subject to their own terms.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Security issues: [SECURITY.md](SECURITY.md).
Code of conduct: [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

## Acknowledgments

Built at the Ahead of Time hackathon by Mistral, ClickHouse, Langfuse and LibreChat
(partners); data courtesy of SANS Internet Storm Center / DShield.