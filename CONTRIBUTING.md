# Contributing

Thanks for your interest in improving ahead-of-time!

## How to contribute

- Bug reports and feature requests: use the GitHub issue templates.
- Small fixes: open a PR directly against `main`.
- Larger changes: open an issue first to discuss the approach.

## Development setup

```bash
git clone https://github.com/luongnv89/ahead-of-time.git
cd ahead-of-time
python3.14 -m venv .venv && source .venv/bin/activate
pip install mistralai langfuse chdb torch timestral pandas mcp
cp .env.example .env   # fill in your keys; never commit .env
python aot_agent_full.py --help
```

Optional, for ATT&CK verification during `propose`:

```bash
mitre-mcp --http --port 8000   # separate terminal
```

## Branching strategy

Feature branches from `main` (`feat/...`, `fix/...`). One concern per branch.

## Commit conventions

[Conventional Commits](https://www.conventionalcommits.org/): `feat:`, `fix:`, `docs:`, `chore:`, `test:`.

## Pull requests

- Fill in the PR template.
- Keep PRs small and focused; one logical change each.
- Never commit secrets (`.env` is gitignored — keep it that way).
- Never add or enable auto-approval of agent proposals; the human approval gate is a hard design constraint (see AGENTS.md).

## Coding standards

- Python 3.14+, type hints where practical, stdlib-first.
- Keep `aot_agent_full.py` the single entry point; do not split logic into hidden import paths.
- Forecasts must come from Timestral; other models only as baselines to beat.

## Testing

- Every subcommand must keep `--help` exiting 0.
- `load` + one `propose --offline` run must work without network.
- Run `python aot_agent_full.py eval --port 23 --from 2026-08-24 --to 2026-11-23 --every 7 --offline` before submitting PRs that touch forecasting or scoring logic.
