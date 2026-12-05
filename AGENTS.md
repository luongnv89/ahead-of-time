# AGENTS.md — ahead-of-time

Hackathon project (Mistral × ClickHouse "Ahead of Time", Paris, Dec 5 2026).
One agent script forecasts botnet/scan activity with Timestral, proposes an
operator action with Mistral, and waits for a human.

## Commands (real, verified)

```bash
source .venv/bin/activate                      # Python 3.14 venv, deps installed
python aot_agent_full.py --help                # lists subcommands
python aot_agent_full.py load                  # load datasets/*.csv into aot.chdb
python aot_agent_full.py propose --port 23 [--as-of YYYY-MM-DD] [--offline] [--llm mistral|anthropic]
python aot_agent_full.py approve <id> --by <name>   # interactive: retype "approve <id>"
python aot_agent_full.py reject <id> --by <name>
python aot_agent_full.py execute <id>          # dry-run only, never touches the real world
python aot_agent_full.py score <id>            # pushes Langfuse scores action_justified + band_coverage
python aot_agent_full.py eval --port 23 --from 2026-08-24 --to 2026-11-23 --every 7 [--offline] [--repeat 5]
python aot_agent_full.py log                   # show proposal log
```

mitre-mcp (optional, for ATT&CK verification in propose):
```bash
mitre-mcp --http --port 8000                   # separate terminal; first run downloads ATT&CK cache
```

## Layout

- `aot_agent_full.py` — the only entry point. Subcommands above.
- `datasets/` — SANS ISC (DShield) daily attack counts: ports 22/23/3389/445 + daily total, 2023-01-01 → 2026-12-04. License CC BY-NC-SA 4.0. Source: `https://isc.sans.edu/api/porthistory/<port>`.
- `aot.chdb/` — regenerable local ClickHouse (chdb) store; rebuild with `load`. Gitignored.
- `.env` — secrets (MISTRAL_API_KEY / ANTHROPIC_API_KEY, LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY / LANGFUSE_BASE_URL). Gitignored, mode 600. Env overrides: `LLM_PROVIDER`, `MISTRAL_MODEL`, `ANTHROPIC_MODEL`, `TIMESTRAL_MODEL`, `AOT_DB`, `MITRE_MCP_URL`.
- `_archive/` — old drafts and the lite agent. Gitignored. Do not edit; historical only.
- `README.md` — run sheet: backtest baseline, demo moment, setup.

## Constraints (hard)

1. **Never approve, execute, or auto-approve a proposal.** Approval is a human act in an interactive terminal, retyping `approve <id>`. No `--yes` flag exists or may be added.
2. **Never commit or print secrets.** `.env` stays gitignored. Do not paste key values into chat, commits, or Langfuse.
3. **Forecasts come from Timestral** (`TIMESTRAL_MODEL`, default `mistralai/Timestral-123M`); the LLM only decides and explains. Other models only as baselines to beat.
4. **Every forecast must be logged with when it was made and which model size** (hackathon ground rule) before adding new forecast paths.
5. **Every agent run must produce a Langfuse trace** if keys are set; keep the OTel span wrapper intact.
6. `execute` is a dry-run by design. Do not wire it to real firewalls, blocklists, or tickets.
7. Do not push or open PRs without the user asking. No `Co-Authored-By` lines.

## Done when

- `propose` produces a proposal with a Timestral forecast band, verified ATT&CK IDs (if mitre-mcp is up), and a prescription that states the action AND its uncertainty.
- `eval` prints a hit rate over the requested window; honest about misses.
- `score` pushes both Langfuse scores for a proposal with ≥7 days of actuals after as-of.
- Tests/smokes: `--help` exits 0 for every subcommand; `load` + one `propose --offline` run works without network.

## Token efficiency

- Read `aot_agent_full.py` top-down only when changing agent logic; the CLI wiring is at the bottom (~line 530+).
- Backtest numbers live in `README.md` (baseline section) — don't re-derive them by running `eval` unless asked; a full `eval` run takes ~40 s on CPU.
- Datasets are small (240 KB total); no need to sample or truncate when reading.