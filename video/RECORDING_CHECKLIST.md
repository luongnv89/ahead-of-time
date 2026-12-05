# Recording checklist — Ahead of Time demo video (300 s cap · target 4:35)

One clip per segment → `video/clips/01.mov` … `13.mov` (macOS Cmd+Shift+5, 1920×1080, 30 fps).
Voice-over AFTER all clips exist (`video/audio/NN.wav`, cues in `demo.srt`).
Shots follow the phase spine: `1 Collect · 2 Forecast · 3 Prescribe · 4 Human decision · 5 Execute · 6 Learn`.

## Pre-flight (10 min, do once)
- [ ] Do-not-disturb ON, hide Dock, close unrelated tabs/windows (keep ONLY: dashboard, Langfuse, ClickHouse console)
- [ ] Terminal font ≥ 20 pt, clean prompt, `cd ~/buildspace/luongnv89/ahead-of-time`
- [ ] Dashboard server running: `cd ~/buildspace/luongnv89/ahead-of-time && .venv/bin/python dashboard/server.py --port 8765` → verify http://127.0.0.1:8765/ loads
- [ ] mitre-mcp up: `mitre-mcp --http --port 8000` in another terminal (needed if a fresh propose runs through the dashboard)
- [ ] ClickHouse Cloud console open in a browser tab, SQL playground ready, logged in (no credentials visible on screen)
- [ ] Langfuse project open: https://cloud.langfuse.com/project/cmxaef8ve00uqad0e0djqrugj — on the traces list, NOT settings
- [ ] Proposals exist: d9f0f797 (port 445, pending) and c0cd4ad4 (port 21, ask_human) — verify on http://127.0.0.1:8765/ Proposals tab
- [ ] NO `.env` content, API keys, Langfuse/ClickHouse secret keys, connection strings, personal email visible anywhere

## Recommended record order
1 → 2 → 3 → 4 (easy/static-ish) → 5, 9, 12 (slides/diagrams) → THEN live run: 6 → 7 → 8 → 10 → 11 → 13.
(Segment 05 grew to ~20 s: Diagram 1 dataflow + Diagram 3 topology; if the total slips past 4:40, drop the Diagram 3 beat.)
(The live approve in 10 must precede the audit query in 11; the Langfuse trace in 07 must be of the run in 06.)
(Timing: segment 07 grew by ~5 s (Scores tab + cost-line beats, each marked "drop first if over time") → total 4:35. If the total slips past 4:30, drop those two beats — the original 270 s plan is intact without them.)

---

## Segment 01 — 00:00–00:08 — Hook
- [ ] Open http://127.0.0.1:8765/ → Overview
- [ ] Let the "Attack volume — all 21 services, last 120 days" chart sit ~6 s
- [ ] Hover the chart once (tooltip with exact values = good visual)
- [ ] Phase chips overlay added in edit (all grey)

## Segment 02 — 00:08–00:20 — Problem
- [ ] Slow pan down to "Forecast vs reality — logged predictions (aot.forecasts)" panel
- [ ] Hold ~8 s

## Segment 03 — 00:20–00:42 — Phase 1 COLLECT: ClickHouse Cloud
- [ ] ClickHouse Cloud console → SQL playground, run in order:
  1. `SELECT count(), min(date), max(date) FROM aot.attacks;`
     → expect 30,134 rows · 2023-01-01 → 2026-12-05
  2. `SELECT count() FROM aot.intel;`
     → expect ~586,000
  3. `SELECT count(DISTINCT port) FROM aot.attacks;` → expect 21 (optional if time-tight)
- [ ] Brief cut to terminal: `crontab -l` (shows the 06:00 feed_clickhouse.py line; blur any path with a username if needed)
- [ ] Do NOT show: console credentials, connection strings, other databases

## Segment 04 — 00:42–00:55 — Phase 2 FORECAST: the watcher
- [ ] Terminal: `cat logs/auto_forecast.log` (shows `no fresh data — nothing to do` lines — that IS the no-op proof)
- [ ] Optional console query: `SELECT count() FROM aot.forecasts;` (ledger size; 96+ at time of writing)
- [ ] Overlay (edit): `verified: 20/20 fresh ports in 75 s · second run: no-op`

## Segment 05 — 00:55–01:15 — Architecture + topology diagrams
- [ ] Full-screen `video/diagrams.html` → Diagram 1 (Mermaid flowchart, the 6-phase dataflow; render-verified)
- [ ] Scroll down → Diagram 3 (system topology — where everything lives: ISC → ClickHouse tables → agents → human gate, Langfuse observing); ~5 s
- [ ] Hold ~15 s total, pan slowly left→right
- [ ] Every node labeled with sponsor tech: ClickHouse Cloud, Timestral, Mistral Large 4, Langfuse
- [ ] Hide bookmarks bar / browser chrome (full-screen the browser window, e.g. Cmd+Ctrl+F)

## Segment 06 — 01:12–01:55 — Phase 2/3: guided forecast run (CORE)
- [ ] Dashboard → Overview → "Guided run — forecast → proposal → decision" panel
- [ ] Port selector: type `445`
- [ ] Click **▶ Run forecast**
- [ ] Let the steps light up: read → plan → forecast (Timestral) → log → context → decide → gate (~66–75 s real time)
- [ ] Let the dataflow strip light node by node: ISC feeds → ClickHouse → Timestral → Context → Decider → Human gate
- [ ] Wait for "✓ Forecast pipeline complete" + proposal link + "view Langfuse trace ↗" link
- [ ] Time-lapse ×2 in edit is fine; do NOT fake or re-shoot with a cached run
- [ ] NOTE: this run creates a NEW proposal — record the id shown; shots 07/08 use this run's trace.
      If time is tight you may reuse existing d9f0f797 for shot 08's card, but shot 07's trace must match shot 06's run.

## Segment 07 — 01:55–02:27 — Langfuse trace + scores + forecast overlay
- [ ] Click "view Langfuse trace ↗" (from segment 06's result)
- [ ] Show orchestrator span → child spans (forecaster / context / decider)
- [ ] Hover latency + token usage on 2–3 spans
- [ ] ADDED BEAT (~5 s) — *drop first if over time*: open the trace → **Scores** tab → show `action_justified` + `band_coverage` values for this run (pushed by the CLI `score`/eval step; makes the scored evaluation visible on camera)
- [ ] ADDED BEAT (~3 s) — *drop first if over time*: brief pan back to the guided-run result panel (segment 06) — point at the **cost line** in the run result (cost per run, alongside latency)
- [ ] Back to dashboard → scroll up to the history chart
- [ ] Show the forecast overlay: orange dashed expected line + shaded p10–p90 band
- [ ] Hover the band once (values tooltip)
- [ ] Do NOT show: Langfuse project settings, org name, other projects, any secret in URLs

## Segment 08 — 02:27–02:55 — Phase 3 PRESCRIBE: live proposal
- [ ] Dashboard → **Proposals** tab → select **d9f0f797** (port 445, pending, raise_alert_level)
- [ ] Slow scroll: action badge → reason (p90 42,139 on 2026-12-07 = 1.56× avg 27,047, threshold 1.25×) → techniques T1046 / T1190 / T1110 → confidence medium
- [ ] Brief cut (2–3 s) to **c0cd4ad4** (port 21) → show the ask_human question box ("stop and ask")
- [ ] Overlay cards added in edit (exact text in storyboard row 08)

## Segment 09 — 02:55–03:20 — Phase 6 LEARN: backtest cards
- [ ] Full-screen the 3-card data slide (numbers final in storyboard row 09 — copy verbatim)
- [ ] Cards appear one by one (edit or slide build)
- [ ] Do not paraphrase numbers on the card — they are graded for accuracy

## Segment 10 — 03:20–03:45 — Phase 4 HUMAN DECISION: approve at the gate
- [ ] Dashboard → Proposals → d9f0f797 (or the new proposal from segment 06 if you prefer)
- [ ] Type your **operator name** in the operator-name field
- [ ] Click **Approve**
- [ ] Watch decision steps light up: gate → record (CLI TTY gate) → execute (dry run) → trace
- [ ] Show the CLI confirmation echoed in the run output (server types `approve <id>` + confirmation into the CLI PTY — the human gate is preserved)
- [ ] This approval is real and fine — execution is dry-run only

## Segment 11 — 03:45–04:03 — Phase 5 EXECUTE: dry run + audit
- [ ] ClickHouse console → SQL playground:
  `SELECT id, ts, event FROM aot.events ORDER BY ts DESC LIMIT 10;`
  → the approval/execution events from segment 10 must be at the top (run AFTER segment 10)
- [ ] Optional second query: `SELECT * FROM aot.forecasts ORDER BY created_at DESC LIMIT 5;` (logged forecast ledger)
- [ ] Brief cut to the decision's Langfuse trace (link shown in segment 10's result if present)
- [ ] Overlay: `execute = dry run only · score = Langfuse (action_justified, band_coverage)`

## Segment 12 — 04:03–04:23 — Phase 6 LEARN: future work loop
- [ ] Full-screen `video/diagrams.html` → Diagram 1, focus on the ⑥ Learn subgraph + dashed loop arrow (badge `FUTURE WORK — not built` added in edit)
- [ ] Optional 2nd beat: Diagram 2 (proposal-lifecycle sequence diagram) on the same page, scroll to it
- [ ] Hold ~18 s

## Segment 13 — 04:23–04:35 — Close
- [ ] Full-screen https://luongnv.com/ahead-of-time/ (landing page — carries sponsor labels)
- [ ] Hold ~8 s → end card: `luongnv.com/ahead-of-time · github.com/luongnv89/ahead-of-time · Apache-2.0` + `Timestral · Mistral Large 4 · ClickHouse Cloud · Langfuse`

---

## ClickHouse console query cheat-sheet (segment 03 / 04 / 11)
```sql
-- 03: the collected data
SELECT count(), min(date), max(date) FROM aot.attacks;      -- 30,134 · 2023-01-01 → 2026-12-05
SELECT count() FROM aot.intel;                              -- ~586,000
-- 04: the forecast ledger
SELECT count() FROM aot.forecasts;
-- 11: the decision audit
SELECT id, ts, event FROM aot.events ORDER BY ts DESC LIMIT 10;
SELECT * FROM aot.forecasts ORDER BY created_at DESC LIMIT 5;
```

## Post-recording
- [ ] Assemble clips with captions (`demo.srt` — regenerate cues for the 13-shot script; old 10-cue file is stale) and check total ≤ 300 s
- [ ] Verify graded observability shots survived the cut: segment 07's Scores tab (action_justified + band_coverage) and the cost line in the guided-run result panel — both marked "drop first if over time", but if either was dropped, re-cut it in from the 07 raw take
- [ ] Verify required-stack visibility: Timestral (S4/S6/S7), Mistral Large 4 (S6/S8), ClickHouse Cloud (S3/S11), Langfuse (S7/S10/S11/S13)
- [ ] Verify honest misses visible: shot 09 cards (no skill past day 3 · naive beats short windows · band coverage below nominal)
- [ ] Final frame-exact check: no secrets in any frame (scrub 03, 04, 06, 10, 11 especially — terminal + console shots)
