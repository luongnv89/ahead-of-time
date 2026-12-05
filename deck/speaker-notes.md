# Speaker notes — Ahead of Time pitch deck (5 min slot)

The whole deck follows one spine, shown on slide 1 and used as the kicker on every slide:
**1 Collect · 2 Forecast · 3 Prescribe · 4 Human decision · 5 Execute · 6 Learn.**

## Slide 1 — Ahead of Time
Time: 10 s
Luong, Paris. Ahead of Time forecasts the next internet attack wave — then prescribes the operator action, with a human in the loop. Built today. One spine, six phases: collect, forecast, prescribe, human decision, execute, learn.

## Slide 2 — Operators see the wave only after it breaks
Time: 20 s
Operators watch DShield numbers rise — but the data lags. Nobody asks: what comes next week, and what should I do? We built an agent team that answers both, over 21 ISC honeypot port series spanning three years — about 1,434 days each.

## Slide 3 — Four resources, one pipeline, a human at the gate
Time: 30 s
Read the diagram left to right — that's the spine. Phase 1: ISC data is collected into ClickHouse Cloud; the data lives there and SQL does the aggregation. Phase 2: fresh data in ClickHouse triggers Timestral forecasting, logged to the forecast ledger. Phase 3: Mistral Large 4 agents — context plus decider — turn forecast and MITRE ATT&CK context into a prescription, or stop and ask. Phase 4: a human approves at a TTY gate. Phase 5: dry-run execute, decision recorded in aot.events. Phase 6: score. Every phase traced in Langfuse. The second diagram is the system topology — where everything LIVES: ISC feeds ClickHouse tables (metrics, forecasts, proposals, events), the agent tier reads and writes those tables, the operator console and approval gate sit on top, and Langfuse observes every component.

## Slide 4 — The data lives in ClickHouse — SQL does the aggregation
Time: 20 s
Thirty thousand attack rows across twenty-one ports, five hundred eighty-six thousand DShield notable IPs, geo-ASN context, the audit trail — and the forecast ledger: every forecast stored with model and timestamp, ninety-six rows and counting. One Langfuse trace per run, two to six thousand input tokens per decision, two scored evaluations.

## Slide 5 — The pipeline runs itself — fresh data triggers forecasting
Time: 25 s
Built and running today. Every morning a cron job pulls the ISC series into ClickHouse. A watcher every five minutes forecasts only the ports that actually got fresh data — idempotent, because the forecast ledger says what's already done. Today: twenty of twenty fresh ports forecast in seventy-five seconds. Proposals take about sixty-six seconds each. Humans appear only at the gate.

## Slide 6 — The dashboard walks the operator through a run
Time: 25 s
New today: a guided-run panel. Click "Run forecast" and each step lights up — read, plan, forecast, log, context, decide, gate — while the dataflow strip mirrors the pipeline. The forecast overlays the history chart: orange dashed median with the ten-to-ninety band. On completion, a Langfuse trace link. The proposals tab is where the operator approves — phase four, same async layer. [Demo: run one port end-to-end.]

## Slide 7 — The decider stopped and asked instead of guessing
Time: 45 s
[Live demo, ~30 s of which is silent screen time] Phase three can end two ways: a prescription, or a question. Replaying September 8th, port 23: the forecast's upper band hits 1.3 times the weekly average — just over our 1.25× escalation threshold. But the latest actual is normal and per-source intensity is mixed. So the decider stopped and asked a specific question instead of guessing — three verified MITRE techniques, source context. Now watch: it stops, it asks, and it waits for a human.

## Slide 8 — The decision comes with its range — and a human says yes
Time: 20 s
Phases four and five: every prescription carries its uncertainty. Approval needs a typed confirmation; the decision is recorded in aot.events; execution is dry-run only. Today's live example: port 445, raise the alert level — the ninety-percent band peaks at forty-two thousand, one-point-five-six times the weekly average, techniques verified through MITRE.

## Slide 9 — We backtested on data Timestral never saw — and we show the miss
Time: 20 s
Phase six, honestly. Jury-style holdout: thirty unseen days. Mean error 347 thousand reports per day, MAPE 35 percent, band coverage 77. The November scan wave was under-forecast. We show it, we don't hide it — and we say out loud that days four to seven have no skill.

## Slide 10 — We benchmarked the config — and picked where the model has skill
Time: 20 s
Two experiments, reproducible from the repo. History window: error drops steeply from seven days to ninety, then flattens — full history beats ninety days by less than two percent, while a seven-day history is barely better than naive. Horizon: past day three the model estimates level, not predicts. Default: ninety-day history, three-day horizon — precision only where the model has signal.

## Slide 11 — 123M or 209M? We measured — and kept the small one
Time: 20 s
The Timestral family ships four checkpoints. We benchmarked the biggest against the default. Point accuracy: a wash — under six-tenths of a percent, sometimes worse on short windows. The one honest plus: better-calibrated prediction bands, four points closer to nominal. Cost: one-and-a-half to two times slower. Verdict: keep the small one; the big one is one environment variable away.

## Slide 12 — Closing the loop — learning from the operator
Time: 25 s
Where phase six goes next — explicitly future work, not built. Today the decider's thresholds are fixed and scoring compares prediction vs actual after the fact. The loop we want: use the operator's approve-reject and answer text as a feedback signal, plus the measured gap between the real event in ClickHouse and our prediction, to tune thresholds, per-port windows, and prescription policy over time. The raw material already exists — the score step and the aot.events audit log. Everything built today is open-sourced under Apache-2.0. Try it: clone, load, propose. Thank you.

## Likely questions
1. **"How does this scale to more ports and longer horizons?"** — SQL does the heavy lifting and ClickHouse handles billions of rows; the schema generalizes beyond 21 ports. We benchmarked the horizon: beyond three days the model estimates level rather than predicts, so we quote three days honestly instead of overselling seven.
2. **"What if the decider is wrong?"** — We score every proposal after a week of actuals: action_justified and band_coverage. The holdout shows where it misses and we report that honestly. And a human is always in the loop — nothing executes unsupervised.
3. **"Why a custom agent team instead of one big prompt?"** — Clear roles let you trace where a run went wrong, one span per step in Langfuse. And a first-class ask_human action — stop, ask, wait — is nearly impossible in a single prompt.
4. **"How would the feedback loop actually work?"** — The score step already computes prediction vs actual; aot.events already records approve/reject and answer text. The future work joins the two: gap (real event minus forecast) and the human verdict become tuning signal per port. We deliberately did not build parameter tuning today — the plumbing for it is what exists.

## Before the pitch — placeholders to fill
- **Slide 4** — Langfuse trace view screenshot (project cmxaef8ve00uqad0e0djqrugj).
- **Slide 6** — dashboard guided-run screenshot (history graph → forecast overlay → step progress → trace link).
- **Slide 7** — 20–30 s run clip (proposal screen → Langfuse trace), saved as `deck/assets/backup.mp4`, then swap the placeholder frame for the video — or cut the frame and let the live demo carry it.
- **Slide 12** — demo video slot (≤ 2 min): live run → proposal → human gate → Langfuse trace.