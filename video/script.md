# Ahead of Time — Demo video script (short demo, ≤5:00 cap)

Cap 300 s. Target runtime **4:35** (25 s buffer). Screen recording 1920×1080, 30 fps.

**Canonical story spine** (used consistently across landing page, deck and video — every
shot carries its phase tag):

> **1 Collect · 2 Forecast · 3 Prescribe · 4 Human decision · 5 Execute · 6 Learn**

Live system being shown (all real, built today):

- ISC API → `scripts/feed_clickhouse.py` (cron 06:00 daily) → **ClickHouse Cloud**
  (`aot.attacks` 30,134 rows · 21 ports · 2023-01-01 → 2026-12-05; `aot.intel` 586k DShield rows)
- `scripts/auto_forecast.py` watcher (cron */5) — forecasts only ports with fresh data,
  idempotent via the `aot.forecasts` ledger (verified: 20/20 fresh ports in 75 s, second run no-op)
- Dashboard guided flow (`http://127.0.0.1:8765/`) → propose (~66 s/port, Mistral Large 4)
  → human gate → dry-run execute → score
- Every step traced in Langfuse; decision audit in `aot.events`
- Live proposal **d9f0f797** (port 445 / SMB) + live ask_human proposal **c0cd4ad4** (port 21)

Format per shot: **SCREEN** (what is on camera) · **VO** (voiceover) · **OVERLAY** (final,
data-accurate on-screen text).

---

## S1 — Hook · 00:00–00:08 (8 s)

SCREEN: Dashboard opens on Overview — "Attack volume — all 21 services, last 120 days" chart.
Let it sit 6 s, cursor hovers once (tooltip with exact values).
VO: "This system forecasts the next internet attack wave — then tells a human operator exactly what to do."
OVERLAY: title card bottom-left: `Ahead of Time — forecast → prescription → human gate` + phase chips `1 Collect · 2 Forecast · 3 Prescribe · 4 Human decision · 5 Execute · 6 Learn` (chips grey, none active yet).

## S2 — Problem · 00:08–00:20 (12 s)

SCREEN: same dashboard, pan slowly to the "Forecast vs reality" panel (logged predictions).
VO: "Operators watch DShield scanning rise — but the public data lags. Nobody asks the question that matters: what comes next week, and what should I do about it?"
OVERLAY: callout: `Public data tells you yesterday. You need tomorrow — and a decision.`

## S3 — Phase 1 COLLECT · 00:20–00:42 (22 s)

SCREEN: ClickHouse Cloud console (SQL playground), clean query pane. Run three queries in order:
1. `SELECT count(), min(date), max(date) FROM aot.attacks;`
2. `SELECT count() FROM aot.intel;`
3. Brief cut to `crontab -l` showing `0 6 * * * … scripts/feed_clickhouse.py`.
VO: "SANS ISC feeds twenty-one ports, every day, into ClickHouse Cloud — thirty thousand daily series rows since 2023, plus 586 thousand labeled DShield IPs. A cron job refetches at 06:00. The data lives in ClickHouse; SQL does the aggregation."
OVERLAY (data card, right side):
`aot.attacks — 30,134 rows · 21 ports · 2023-01-01 → 2026-12-05`
`aot.intel — 586,000 DShield notable-IP rows`
`feed_clickhouse.py — cron 06:00 daily (ISC API)`
Phase chip lights: **1 COLLECT**.

## S4 — Phase 2 FORECAST (trigger) · 00:42–00:55 (13 s)

SCREEN: terminal, `cat logs/auto_forecast.log` (shows `no fresh data — nothing to do` no-op lines), then one line explaining the watcher; optionally `SELECT count() FROM aot.forecasts;` in the console.
VO: "A five-minute watcher compares the newest attack day against the forecast ledger. Fresh data in ClickHouse triggers Timestral — only for ports that are actually fresh. It's idempotent: twenty ports forecast in 75 seconds, and a second run does nothing."
OVERLAY:
`auto_forecast.py — cron */5 · data-triggered · idempotent`
`verified: 20/20 fresh ports in 75 s · second run: no-op`
`aot.forecasts — every forecast logged: when · model · horizon · band`
Phase chip: **2 FORECAST**.

## S5 — Architecture / dataflow · 00:55–01:12 (17 s)

SCREEN: full-screen `video/diagrams.html` (Mermaid, dark theme, project palette) — Diagram 1,
a left→right flowchart with six labeled subgraphs (the phases) and a Langfuse tracing bar:
`ISC feeds → feed_clickhouse.py (cron 06:00) → ClickHouse Cloud (aot.attacks 30,134 rows ·
21 ports · 2023-01-01→2026-12-05 · aot.intel 586k) → auto_forecast.py watcher (cron */5,
idempotent) → Timestral forecast (logged: aot.forecasts) → Mistral Large 4 agents
(Forecaster · Context · Decider, ATT&CK via mitre-mcp) → Human gate (approve/reject/answer,
TTY) → execute (dry run) → score (Langfuse)`, with the dashed ⑥ Learn feedback-loop arrow
back to Timestral and a Langfuse node under everything.
VO: "Here is the whole pipeline. Fresh ISC data lands in ClickHouse Cloud; a watcher triggers Timestral to forecast; Mistral Large 4 agents turn forecast plus ATT&CK context into a prescription; a human decides; execution is a dry run; Langfuse traces every step."
OVERLAY: the six phase chips re-appear above the diagram, each anchored to its nodes:
`1 Collect` over ISC→ClickHouse · `2 Forecast` over watcher→Timestral · `3 Prescribe` over the agents ·
`4 Human decision` over the gate · `5 Execute` over dry-run → `6 Learn` over score/audit.

## S6 — Phase 2/3 · Guided run on the dashboard · 01:12–01:55 (43 s) — CORE DEMO

SCREEN: dashboard Overview, "Guided run — forecast → proposal → decision" panel.
Click beats: port selector `445` → click **▶ Run forecast** → watch the step list light up in
real time: `read (ClickHouse) → plan → forecast (Timestral) → log (aot.forecasts) → context (ATT&CK + intel) → decide → gate` while the dataflow strip `ISC feeds → ClickHouse → Timestral → Context → Decider → Human gate` lights node by node. (~66–75 s run: record live, cut to 30–35 s with a "×2" time-lapse tag, keep the strip lighting up.)
VO: "The operator just clicks Run forecast for port 445 — SMB. Watch the pipeline: reading history from ClickHouse, the orchestrator planning, Timestral forecasting, the result logged, the context agent pulling ATT&CK techniques, the decider prescribing… and it stops at a human gate. That stop is the product."
OVERLAY: live step labels are on-screen already; add caption chip `port 445 · propose ≈ 66 s · Mistral Large 4` and `Langfuse trace: every step, with tokens`.
Phase chips: **2 FORECAST → 3 PRESCRIBE**.

## S7 — Langfuse trace + forecast overlay · 01:55–02:27 (32 s)

SCREEN: (a) run completes — click the "view Langfuse trace ↗" link that appears under the run result → Langfuse shows the run's trace: orchestrator span + child spans (forecaster / context / decider) with latency + token usage → open the **Scores** tab: `action_justified` + `band_coverage` for this run (~5 s, drop first if over time) → brief pan back to the guided-run result, point at the **cost line** (~3 s, drop first if over time); (b) back to dashboard, scroll up to the history chart — the new forecast is overlaid: orange dashed expected line + shaded p10–p90 band; hover shows values.
VO: "Every step is traced in Langfuse — plan, forecast, context, decision, with latency and tokens per span — and every run is scored and costed: the trace carries its eval scores, and the run result shows its cost per run. And the forecast appears right on the operator's history chart: expected volume, with the ten-to-ninety band."
OVERLAY: `Langfuse — trace per agent step · 2 evals scored: action_justified + band_coverage` + `cost per run — guided-run result` + `forecast overlay: p10–p90 band, hover for values`.
Phase chip: **2 FORECAST**.

## S8 — Phase 3 PRESCRIBE · the live proposal · 02:27–02:55 (28 s)

SCREEN: dashboard → **Proposals** tab → select **d9f0f797** (port 445, pending). Slow scroll through the detail: action, reason, techniques. Brief cut to ask_human proposal **c0cd4ad4** (port 21) question box — 2–3 s only.
VO: "This is a live proposal from today: raise the alert level on port 445. The p90 peak hits 42 thousand on December the seventh — one-and-a-half times the weekly average, past our escalation threshold. Techniques: network service discovery, exploit of public-facing apps, brute force — each re-verified through the MITRE MCP server. And when signals disagree, the decider doesn't guess: it stops and asks — like this live question on port 21."
OVERLAY (data card):
`d9f0f797 · port 445 (SMB) · raise_alert_level · confidence: medium`
`p90 peak 42,139 on 2026-12-07 = 1.56× last-7-day avg 27,047 — threshold 1.25×`
`T1046 Network Service Discovery · T1190 Exploit Public-Facing App · T1110 Brute Force — re-verified via mitre-mcp`
`stop-and-ask: first-class ask_human when signals disagree (live: c0cd4ad4, port 21)`
Phase chip: **3 PRESCRIBE**.

## S9 — Phase 6 LEARN (evidence) · honest backtests · 02:55–03:20 (25 s)

SCREEN: static data-card slide (three cards, appear one by one).
VO: "We're honest about what works. Error plateaus around ninety days of history — more data stops helping. There's skill in the next one to three days, and none past day three — naive beats the short windows. Bigger model, barely better: we kept the 123-million-parameter one."
OVERLAY (final numbers — three cards):
**History sweep** (port 23, 7-day horizon, MAE): `7d 587,316 · 30d 456,511 · 90d 405,596 · full 397,003 · naive 573,830` — caption: `error plateaus ~90 days`
**Horizon** (MAE / MAPE): `1d 281,668 / 30.5% · 3d 353,123 / 35.9% · 7d 397,003 / 36.3%` — caption: `no skill past day 3 — naive beats short-window models`
**Model size**: `123M vs 209M: ≤0.6% MAE gain, worse on short windows, better bands (80% vs 76%) — verdict: keep 123M (opt-in: TIMESTRAL_MODEL)`
footer line: `tuned defaults: 90-day history · 3-day horizon · cross-port: 445 MAE 7,155 (29.9%) · 22 MAE 341,052 (36.1%)`
`band coverage below nominal — reported, not hidden`
Phase chip: **6 LEARN**.

## S10 — Phase 4 HUMAN DECISION · approve at the gate · 03:20–03:45 (25 s)

SCREEN: dashboard → Proposals → d9f0f797. Type the **operator name** in the operator-name field, click **Approve** → the decision run steps light up: `Human decision received → Recorded through the CLI (TTY gate) → Dry-run execution → Langfuse trace updated`. Show the CLI confirmation text echoed in the run output.
VO: "The human gate. The operator types their name and approves — the decision is recorded through the CLI's TTY confirmation, never written by the server. The decision, with its trace, lands in the audit log."
OVERLAY: `decision steps: gate → record (CLI TTY gate) → execute (dry run) → Langfuse trace` + `aot.events — append-only audit`
Phase chip: **4 HUMAN DECISION**.

## S11 — Phase 5 EXECUTE · dry run + score · 03:45–04:03 (18 s)

SCREEN: ClickHouse console: `SELECT id, ts, event FROM aot.events ORDER BY ts DESC LIMIT 10;` — the approval/execution events visible at the top; brief cut to the Langfuse trace for the decision.
VO: "Execution is a dry run — nothing touches the real world unsupervised. Every event is in the audit table, and once real data arrives, the score step checks whether the action was justified."
OVERLAY: `execute = dry run only · score = Langfuse (action_justified, band_coverage)`
Phase chip: **5 EXECUTE**.

## S12 — Phase 6 LEARN · future work: the feedback loop · 04:03–04:23 (20 s)

SCREEN: full-screen `video/diagrams.html` again — Diagram 1 with the ⑥ Learn subgraph highlighted
(dashed feedback-loop node), optionally cut to Diagram 2 (proposal-lifecycle sequenceDiagram:
Operator → Dashboard → CLI → ClickHouse → Timestral → Langfuse). Big clear badge: **FUTURE WORK** (not built).
VO: "Next: close the loop. Every event gives us the gap between the prediction and the real attack — combined with the operator's decision, that becomes feedback that tunes the model and the decision thresholds, so every event makes the next prescription better. The score step and the audit log already capture what's needed."
OVERLAY: badge `FUTURE WORK — not built` + text:
`score (Langfuse) + aot.events → gap(real event, forecast) × operator decision → tune Timestral params + escalation threshold`
Phase chip: **6 LEARN**.

## S13 — Close · 04:23–04:35 (12 s)

SCREEN: landing page https://luongnv.com/ahead-of-time/ full screen (it carries the required-stack labels), hold; end card with repo.
VO: "Built today at the Ahead of Time hackathon in Paris — Mistral, ClickHouse, Langfuse. Open-sourced under Apache-2.0. Thank you."
OVERLAY: `luongnv.com/ahead-of-time · github.com/luongnv89/ahead-of-time · Apache-2.0` + sponsor row: `Timestral · Mistral Large 4 · ClickHouse Cloud · Langfuse`.

---

**Runtime check:** 8+12+22+13+17+43+32+28+25+25+18+20+12 = **275 s = 4:35** (25 s under cap; S7 carries two extra "drop first if over time" beats — the scored-evaluation Scores tab + cost line — without them the plan returns to 270 s).

Notes:
- Required-stack visibility is graded: Timestral (S4, S6, S7), Mistral Large 4 (S6, S8),
  ClickHouse Cloud (S3, S11), Langfuse (S7, S10, S11, S13) — each visibly used on camera.
- Honest misses stay on camera: S9 (no skill past day 3, naive beats short windows, band
  coverage below nominal).
- No secrets on screen: never show `.env`, API keys, Langfuse/ClickHouse secret keys,
  connection strings with credentials, or shell history.
