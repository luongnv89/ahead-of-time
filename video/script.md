# Ahead of Time — Demo video script (5-minute submission)

Cap: 300 s (assumed 5-min demo slot from event.json). Target: 295 s (cap minus 5 s margin).

## 00:00–00:10 Hook
On screen: the decider's output — prescription with its uncertainty band, or the ask_human question when the signal is ambiguous
Say: "This system forecasts the next internet attack wave — then tells a human operator exactly what to do."

## 00:10–00:25 Problem
On screen: a network operations dashboard showing DShield/ISC numbers rising after the wave has already hit
Say: "Operators watch botnet scanning rise — but the public data lags. Nobody asks: what comes next week, and what should I do?"

## 00:25–00:55 Demo step 1: the question
On screen: terminal, `python aot_agent_full.py propose --port 23 --as-of 2026-09-08`
Say: "We replay September 8th on port 23 — the week before a scan wave. One command starts the agent run."

## 00:55–01:30 Demo step 2: the orchestrator's plan
On screen: Langfuse trace opening — orchestrator span, then three child spans (forecaster, context, decider), each with latency and tokens
Say: "One Langfuse trace per run. The orchestrator plans three steps; each agent owns one step and logs its cost."

## 01:30–02:15 Demo step 3: SQL + forecast
On screen: ClickHouse query running (per-source intensity, 21 series aggregated), then the Timestral forecast output with its p10-p90 band
Say: "ClickHouse does the heavy lifting — intensity ratios across 21 ports. Timestral forecasts over that SQL."

## 02:15–03:05 Demo step 4: the decision with its range
On screen: the decider's prescription — p90 670,108 vs average 514,846, threshold 1.25x — then it STOPS and asks: "Is this residual noise, or a new wave?" with three verified MITRE techniques and BG/RU/US source context
Say: "The forecast hits 1.3 times the weekly average — just over our threshold. But the latest actual is normal, and per-source intensity is mixed. So the decider stopped and asked a specific question."

## 03:05–03:45 Demo step 5: the backtest
On screen: holdout results — 30 unseen as-of dates, mean MAE 346,855/day, MAPE 35.4%, band coverage 77% — then the November 9-15 scan-wave miss (peak 3.75M, under-forecast, MAPE 46-53%)
Say: "Jury-style holdout: thirty unseen days. Mean error 347 thousand reports per day, MAPE 35 percent. The November scan wave was under-forecast — reported, not hidden."

## 03:45–04:20 Demo step 6: human approval gate
On screen: terminal showing `approve d81bdcc1` requiring a typed confirmation, then `execute d81bdcc1` showing dry-run output
Say: "Every prescription needs a typed human confirmation. Execution is dry-run only — nothing touches the real world unsupervised."

## 04:20–04:45 How it's built
On screen: architecture diagram — Orchestrator (Mistral Large 4) → Forecaster (Timestral over ClickHouse SQL) + Context (MITRE ATT&CK, DShield intel) + Decider (prescription or ask_human); sponsor tech labelled on every box
Say: "One orchestrator plans; three agents own the steps. Timestral forecasts, Mistral Large 4 decides, ClickHouse stores it all, Langfuse traces every run."

## 04:45–04:55 Close
On screen: repo link github.com/luongnv89/ahead-of-time, Apache-2.0 badge, event logo
Say: "Built today at the Ahead of Time hackathon in Paris. Open-sourced under Apache-2.0. Thank you."