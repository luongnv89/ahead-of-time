# Full agent with mitre-mcp: run sheet (aot_agent_full.py)

Tested by Sage on 2026-12-04 (Linux, Python 3.14, mitre-mcp 0.4.0, mcp 2.3.0, chdb 4.5.1, Timestral-123M), everything except the live Mistral call and Langfuse export (no keys here).

## What's new vs aot_agent.py
1. **Real mitre-mcp**, not a stub. The agent gets 3 mitre-mcp tools (look up a technique by ID, list techniques for a tactic, list techniques a mitigation covers) through MCP over HTTP.
2. **Guardrail re-checks every ATT&CK ID through mitre-mcp.** An ID that doesn't exist makes the proposal `invalid` (tested: `T9999` rejected, `T1110.001` → "Password Guessing" accepted). Also rejects unknown actions and reasons with no number.
3. **`--as-of DATE`**: replay any past day. The forecast only sees data before that date.
4. **`score <id>`**: once 7 days of actuals exist after as-of, checks whether the action was justified and pushes 2 Langfuse scores: `action_justified` (1/0) and `band_coverage`.
   Rule: a week is *elevated* if its peak is >25% above the previous week's average; the action is justified if it escalated exactly when the week was elevated.
5. **`eval`**: replay many dates in one go and print the hit rate; `--repeat 5` also reports consistency.
6. **Approval is stricter**: interactive terminal only, and you retype `approve <id>`. The `--yes` test flag is gone.

## Setup (once, ~10 min)
```bash
cd ~/aot && source .venv/bin/activate
pip install mcp mitre-mcp anthropic  # plus what you already have: torch timestral pandas chdb mistralai langfuse
mitre-mcp --http --port 8000         # terminal 2; first run downloads ATT&CK data to ~/.cache/mitre-mcp
```
Keys go in a `.env` file next to the script (never in chat): `MISTRAL_API_KEY` and/or `ANTHROPIC_API_KEY`, `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_BASE_URL=https://cloud.langfuse.com` (`LANGFUSE_HOST` also works). The script loads it at start; a variable already exported in the shell takes precedence. With both LLM keys set, Mistral is used unless you pass `--llm anthropic` (or set `LLM_PROVIDER=anthropic`); `ANTHROPIC_MODEL` defaults to `claude-opus-5-5`.

## Run
```bash
python aot_agent_full.py load
python aot_agent_full.py propose --port 23 --as-of 2026-09-08 --offline   # plumbing: real mitre-mcp, no Mistral
python aot_agent_full.py propose --port 23 --as-of 2026-09-08             # the real agent
python aot_agent_full.py approve <id> --by Luong                          # retype "approve <id>"
python aot_agent_full.py execute <id>                                     # dry run
python aot_agent_full.py score <id>                                       # justified? → Langfuse
python aot_agent_full.py log
```

## Baseline to beat (offline rule, real data, tested here)
`eval --port 23 --from 2026-08-24 --to 2026-11-23 --every 7 --offline` (14 weekly dates, ~40 s on CPU):
- the fixed rule ("escalate if forecast p90 > 1.5 × last week's average") was **justified 7/14**;
- the forecast band covered 70% of actual days on these volatile weeks.

**Run the same `eval` without `--offline` on Saturday.** If Mistral Large 4 beats 7/14, that's your strongest slide line: "a fixed threshold gets 7 of 14 weeks right; the agent gets N." If it doesn't, say so honestly and show where it fails: judges respect that.
Then `eval ... --repeat 5` on 3–4 dates for the consistency number.

## Demo moment
- Replay **8 Sep** (just before the September wave): forecast → the agent's call → ATT&CK IDs verified live by mitre-mcp → approve → dry run → `score` shows what really happened next (peak 805,788 vs a 514,846 average: an elevated week).
- Then open the trace in Langfuse: the mitre-mcp calls appear as tool spans, with the scores attached.

## If mitre-mcp is down
The script exits with a clear message ("cannot reach mitre-mcp ... start it with ..."). Start it again; cache makes restart < 2 s.
