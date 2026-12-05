# Recording checklist — Ahead of Time demo video (300 s cap)

One clip per segment → `video/clips/01.mov` … `10.mov` (macOS Cmd+Shift+5, 1920×1080, 30 fps).
Voice-over recorded AFTER all clips exist (`video/audio/NN.wav`, cues in `demo.srt`).

## Pre-flight (5 min, do once)
- [ ] Do-not-disturb ON, hide Dock, close unrelated tabs/windows
- [ ] Terminal font ≥ 20 pt, clean prompt, `cd ~/buildspace/luongnv89/ahead-of-time`
- [ ] NO `.env` content, API keys, or Langfuse secrets visible anywhere on screen
- [ ] Dashboard running: http://localhost:8017 (landing page at /landing for segment 02)
- [ ] mitre-mcp up: `mitre-mcp --http --port 8000` in another terminal (needed for segment 03)
- [ ] Browser: Langfuse project tab + deck.html tab ready but NOT focused

## Segment 01 — 00:00–00:10 — Hook (record FIRST)
- [ ] Show decider output of proposal `d81bdcc1` (the ask_human block)
- [ ] Scroll slowly to the question
- [ ] Numbers visible: p90 670,108 vs 514,846 avg
- VO: "This system forecasts the next internet attack wave — then tells a human operator exactly what to do."

## Segment 02 — 00:10–00:25 — Problem
- [ ] Open http://localhost:8017/landing (or the dashboard overview), let the scan-wave chart sit ~8 s
- [ ] Hover the interactive chart once (shows tooltips — good visual)
- VO: "Operators watch botnet scanning rise — but the public data lags. Nobody asks: what comes next week, and what should I do?"

## Segment 03 — 00:25–00:55 — Demo: the question
- [ ] Clean prompt, type: `python aot_agent_full.py propose --port 23 --as-of 2026-09-08`
- [ ] Hit Enter, let first output lines appear (orchestrator plan)
- VO: "We replay September 8th on port 23 — the week before a scan wave. One command starts the agent run."

## Segment 04 — 00:55–01:30 — Langfuse trace of THIS run
- [ ] Open the trace id printed by segment 03's run in Langfuse
- [ ] Show orchestrator span → 3 child spans (forecaster, context, decider)
- [ ] Hover latency + token usage on each span
- [ ] Do NOT show: project settings, org name, other projects
- VO: "One Langfuse trace per run. The orchestrator plans three steps; each agent owns one step and logs its cost."

## Segment 05 — 01:30–02:15 — SQL + forecast
- [ ] Show the ClickHouse intensity SQL output (per-source, 21 series)
- [ ] Then the Timestral forecast block with p10–p90 band + horizon
- [ ] No ClickHouse credentials or local usernames visible
- VO: "ClickHouse does the heavy lifting — intensity ratios across 21 ports. Timestral forecasts over that SQL."

## Segment 06 — 02:15–03:05 — The decision with its range
- [ ] Scroll to: threshold math (670,108 vs 514,846 = 1.3× vs 1.25×)
- [ ] The ask_human question + 3 verified techniques (T1110/T1595/T1046) + geo/ASN (BG/RU/US)
- VO: "The forecast hits 1.3 times the weekly average — just over our threshold. But the latest actual is normal… so the decider stopped and asked a specific question."

## Segment 07 — 03:05–03:45 — The backtest
- [ ] Run or show: `python aot_agent_full.py eval --port 23 --holdout --days 30`
- [ ] Scroll to: MAE 346,855/day · MAPE 35.4% · coverage 77%
- [ ] Then the Nov 9–15 miss lines (peak 3,748,789, under-forecast)
- VO: "Jury-style holdout: thirty unseen days… The November scan wave was under-forecast — reported, not hidden."

## Segment 08 — 03:45–04:20 — Human approval gate
- [ ] Type `approve d81bdcc1` → show the typed-confirmation prompt (do NOT complete it on camera)
- [ ] Then `execute d81bdcc1` → dry-run output
- VO: "Every prescription needs a typed human confirmation. Execution is dry-run only."

## Segment 09 — 04:20–04:45 — Architecture slide
- [ ] Open `deck/deck.html#4` full screen, let it sit, pan to sponsor labels
- [ ] Hide bookmarks bar / browser chrome
- VO: "One orchestrator plans; three agents own the steps. Timestral forecasts, Mistral Large 4 decides…"

## Segment 10 — 04:45–04:55 — Close
- [ ] Open `deck/deck.html#8`, hold on repo link (github.com/luongnv89/ahead-of-time, Apache-2.0)
- VO: "Built today at the Ahead of Time hackathon in Paris. Open-sourced under Apache-2.0. Thank you."

## Post-recording
- [ ] Send me the clips → I assemble with captions (`demo.srt`, 21 cues) and check total ≤ 300 s
- [ ] Also record the 20–30 s backup clip (proposal screen → Langfuse trace) → `deck/assets/backup.mp4` (unblocks deck --final check)