# Criteria map — Ahead of Time (pitch deck)

Criteria and weights from the official resource pack (event.json still lists none; scoring sheet in plan.md v4 = the spec). Pitch slot: 5 minutes (demos 18:00, 5 min each) — event.json `pitch_minutes` was unknown, assumed 5.

| Criterion (weight) | Slide | Sentence that answers it |
|---|---|---|
| Forecast + prescription quality (25) | 6 | "On a jury-style holdout of 30 unseen days: mean MAE 346,855 reports/day, MAPE 35.4%, band coverage 77% — with the November scan-wave miss reported, not hidden." |
| Multi-agent design (25) | 4 (roles), 3 (stop-and-ask) | "One orchestrator plans; forecaster, context and decider each own one step — and the decider's first-class options include stopping to ask a human." |
| Observability (20) | 5 | "Every agent run is one Langfuse trace with latency, tokens and cost (~2–6k input / 1.6–3.4k output per run), plus two scored Langfuse evals." |
| ClickHouse at scale (15) | 5 (also 4) | "ClickHouse holds 21 port series (30k rows), 393,014 notable IPs and every forecast — and SQL does the aggregation the agents ask for." |
| Decision + impact (15) | 3, 7 | "The decider writes a prescription with its uncertainty next to it, and nothing executes: approval needs a typed confirmation, execute is dry-run." |
| Hidden holdout (bonus) | 6 | Mirrors the jury's holdout with `eval --holdout` (30 unseen as-of dates). |
| Ground rules (5 stated) | 2, 4, 5, 7, 8 | Everything in ClickHouse (4, 5), everything traced (5), Timestral forecasts (4), one backtest shown (6), nothing unsupervised (7), upfront about what was built today (8). |

Prizes: ClickHouse Cloud credits are the named sponsor prize (team.md: goal = overall win) → sponsor slide 8.

Budget check: 300 s slot × 0.9 = 270 s; per-slide Time: lines sum to 270 s. 8 slides ≤ 8 (one per 25 s + 1 for the 5-min slot rounding). Live demo on slide 3 (judging_format contains live-demo + finalist-round) → backup shot row on the slide, screenshots to capture before the pitch.