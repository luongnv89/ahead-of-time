# Ahead of Time — operator dashboard

One-page dark console for the human gate: proposal list, forecast band chart
(p10 / median / p90 vs actuals), approve / reject / answer / execute / score
buttons, and a chatbox that maps plain commands to `aot_agent_full.py`.

Everything is stdlib Python + inline SVG. No npm, no CDN — works offline.

## Run

```bash
cd dashboard
../.venv/bin/python server.py            # http://127.0.0.1:8000
```

Requires `aot.chdb/` to exist (run `../.venv/bin/python aot_agent_full.py load` first).

## What it does

- **Proposals list** (left): every proposal in `aot.events`, newest first, with
  status, action, port, confidence, and a 2-line reason. Click to open.
- **Detail** (right): the ask_human question (if any), reason, verified ATT&CK
  techniques, and an inline SVG chart: last-7 actuals → forecast band with
  p10–p90 shading and median, plus real records after `as_of` when available.
- **Operator controls**: Approve / Reject / Execute (dry run) / Score / Answer.
  You must type your operator name — actions go through the CLI as
  `approve <id> --by <name>` with the confirmation string typed into the CLI's
  PTY prompt, so the human gate in `aot_agent_full.py` is preserved (the
  server never writes decisions to the database itself).
- **Chatbox**: explicit keyword → CLI mapping:
  - `propose 23` / `propose 445 as of 2026-11-20`
  - `approve <id> as <name>` · `reject <id> as <name>`
  - `answer <id> as <name> : <text>` (the demo moment: reply to an ask_human)
  - `execute <id>` · `score <id>` · `what happened` · `help`

## Demo flow (the ask_human moment)

1. Open the dashboard; pick the pending `ask_human` proposal (badge is amber).
2. The question box is highlighted; type your name, press **Answer…**, write
   your reply, send. It records via `answer <id> --by <name> --text …`.
3. Then **Approve** (or Reject) — the CLI prints the confirmation it received.