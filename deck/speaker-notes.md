# Speaker notes — Ahead of Time pitch deck (5 min slot)

## Slide 1 — Ahead of Time
Time: 10 s
Luong, Paris. Ahead of Time forecasts the next internet attack wave — then prescribes the operator action, with a human in the loop. Built today.

## Slide 2 — Operators see the wave only after it breaks
Time: 25 s
Operators watch DShield numbers rise — but the data lags. Nobody asks: what comes next week, and what should I do? We built an agent team that answers both, over 21 port series spanning three years.

## Slide 3 — The decider stopped and asked instead of guessing
Time: 75 s
[Live demo, ~50 s of which is silent screen time] Replaying September 8th, port 23. The forecast's upper band hits 1.3 times the weekly average — just over our escalation threshold. But the latest actual is normal, and per-source intensity is mixed. So the decider stopped and asked a specific question instead of guessing — with three verified MITRE techniques and source context. Now watch: it stops, it asks, and it waits for a human.

## Slide 4 — One orchestrator, three agents, a human gate
Time: 25 s
Clear roles. The orchestrator plans with Mistral Large 4. The forecaster runs Timestral over ClickHouse SQL. The context agent assembles evidence — MITRE ATT&CK, intel, geography. The decider prescribes or asks. A guardrail re-verifies every technique ID before use.

## Slide 5 — Everything lands in ClickHouse — and every run in Langfuse
Time: 25 s
ClickHouse holds 21 series, 393 thousand notable IPs, and every forecast with its timestamp and model. One Langfuse trace per run, with latency and cost: two to six thousand input tokens per decision. Two scored evaluations.

## Slide 6 — We backtested on data Timestral never saw — and we show the miss
Time: 25 s
Jury-style holdout: thirty unseen days. Mean error 347 thousand reports per day, MAPE 35 percent, band coverage 77. The November scan wave was under-forecast. We show it, we don't hide it.

## Slide 7 — The decision comes with its range — and a human says yes
Time: 25 s
Every prescription carries its uncertainty. Approval needs a typed confirmation; execution is dry-run only. In a live scored window: raising the alert caught an elevated week; asking was right the week after.

## Slide 8 — Built today, open-sourced tonight — Apache-2.0
Time: 20 s
Timestral forecasts, Mistral decides, ClickHouse stores it, Langfuse traces it. All built today, open-sourced under Apache-2.0. Try it: clone, load, propose. Thank you.

## Likely questions
1. **"How does this scale to more ports and longer horizons?"** — SQL does the heavy lifting and ClickHouse handles billions of rows; the schema generalizes beyond 21 ports. Timestral is strongest on multi-day horizons, and the demo shows 7 days for speed.
2. **"What if the decider is wrong?"** — We score every proposal after a week of actuals: action_justified and band_coverage. The holdout shows where it misses and we report that honestly. And a human is always in the loop — nothing executes unsupervised.
3. **"Why a custom agent team instead of one big prompt?"** — Clear roles let you trace where a run went wrong, one span per step in Langfuse. And a first-class ask_human action — stop, ask, wait — is nearly impossible in a single prompt.