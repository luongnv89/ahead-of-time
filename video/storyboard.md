# Ahead of Time — Demo video storyboard (shot list)

Cap 300 s · target runtime 4:35 (S1–S13 sum to 275 s). 1920×1080, 30 fps.
One clip per segment → `video/clips/01.mov` … `13.mov` (macOS Cmd+Shift+5).
Voice: own voice, one file per segment `video/audio/NN.wav`, recorded AFTER all clips.

**Phase names (canonical spine, identical across landing/deck/video):**
`1 Collect · 2 Forecast · 3 Prescribe · 4 Human decision · 5 Execute · 6 Learn`
Every shot shows the six phase chips; the active phase lights up.

Before recording: do-not-disturb ON, hide Dock, close unrelated tabs, terminal font ≥ 20 pt,
no `.env` / API keys / Langfuse or ClickHouse secret keys / personal email anywhere on screen.

| # | Time | Phase | Screen | Action (on camera) | Source | Data overlay (final text) | Placeholder / notes |
|---|------|-------|--------|--------------------|--------|---------------------------|---------------------|
| 01 | 00:00–00:08 | — | Dashboard Overview — "Attack volume — all 21 services" chart | Open dashboard, chart sits 6 s, hover once for tooltip | dashboard run (http://127.0.0.1:8765/) | title card: `Ahead of Time — forecast → prescription → human gate` + 6 phase chips (grey) | record live; no placeholder |
| 02 | 00:08–00:20 | — | Same dashboard, pan to "Forecast vs reality" panel | slow pan, 8–10 s | dashboard run | callout: `Public data tells you yesterday. You need tomorrow — and a decision.` | record live |
| 03 | 00:20–00:42 | 1 COLLECT | ClickHouse Cloud console + brief `crontab -l` | run 3 queries in order (see checklist) | clickhouse cloud console + terminal | card: `aot.attacks — 30,134 rows · 21 ports · 2023-01-01 → 2026-12-05` / `aot.intel — 586,000 DShield rows` / `feed_clickhouse.py — cron 06:00 daily (ISC API)` | record live; if console slow, pre-warm queries |
| 04 | 00:42–00:55 | 2 FORECAST | Terminal: `cat logs/auto_forecast.log` (+ optional `SELECT count() FROM aot.forecasts;`) | show no-op watcher lines | terminal / clickhouse console | `auto_forecast.py — cron */5 · data-triggered · idempotent` / `verified: 20/20 fresh ports in 75 s · second run: no-op` / `aot.forecasts — logged: when · model · horizon · band` | record live |
| 05 | 00:55–01:12 | all | Architecture diagram — `video/diagrams.html` (Mermaid, Diagram 1), full screen | hold 15 s, pan across nodes | video/diagrams.html (Mermaid + dark theme) | node labels: ISC feeds → ClickHouse Cloud → trigger watcher → Timestral → Mistral Large 4 agents → Human gate → dry-run → score; Langfuse tracing bar; phase chips ①–⑥ are the subgraph titles | ✅ rendered in `video/diagrams.html` (verified 2026-12-05); record the page full-screen |
| 06 | 01:12–01:55 | 2 FORECAST → 3 PRESCRIBE | Dashboard — "Guided run" panel, port 445 | type port `445`, click ▶ Run forecast, let steps light up; time-lapse ×2 tag if needed (~66–75 s run) | dashboard run | live steps: read → plan → forecast (Timestral) → log (aot.forecasts) → context (ATT&CK+intel) → decide → gate; dataflow strip ISC feeds → ClickHouse → Timestral → Context → Decider → Human gate; caption `port 445 · propose ≈ 66 s · Mistral Large 4` | record live; this is the CORE sequence — do it last, after proposal d9f0f797 exists |
| 07 | 01:55–02:27 | 2 FORECAST | (a) Langfuse trace of THIS run incl. Scores tab; (b) guided-run result cost line; (c) dashboard history chart w/ forecast overlay | click "view Langfuse trace ↗", show orchestrator + child spans, hover latency/tokens; **open the Scores tab → action_justified + band_coverage for this run** (~5 s, drop first if over time); brief pan back to the guided-run result → point at the **cost line** (~3 s, drop first if over time); back to dashboard, show orange dashed forecast + p10–p90 band, hover values | langfuse + dashboard run | `Langfuse — trace per agent step · 2 evals scored: action_justified + band_coverage` / `cost per run — cost line in the guided-run result` / `holdout backtest: MAE 346,855 · MAPE 35.4% · band 77% over 30 unseen dates — benchmarks/holdout-report.md` / `forecast overlay: p10–p90 band, hover for values` | record live; trace must be of the run recorded in shot 06; PLACEHOLDER: fill MAE 346,855 · MAPE 35.4% · band 77% over 30 unseen dates from `benchmarks/holdout-report.md` before recording (artifact generated in parallel — numbers TBD) |
| 08 | 02:27–02:55 | 3 PRESCRIBE | Dashboard → Proposals → d9f0f797 (port 445); brief cut to c0cd4ad4 (port 21, ask_human) | select d9f0f797, slow scroll: action, reason, techniques; then the ask_human question box on c0cd4ad4 | dashboard run | card: `d9f0f797 · port 445 (SMB) · raise_alert_level · confidence: medium` / `p90 peak 42,139 on 2026-12-07 = 1.56× last-7-day avg 27,047 — threshold 1.25×` / `T1046 · T1190 · T1110 — re-verified via mitre-mcp` / `stop-and-ask: first-class ask_human (live: c0cd4ad4, port 21)` | record live; proposals must still exist (pending) |
| 09 | 02:55–03:20 | 6 LEARN | Static data-card slide (3 cards, one by one) | hold; cards appear sequentially in edit | static slide | History sweep (port 23, 7d horizon MAE): `7d 587,316 · 30d 456,511 · 90d 405,596 · full 397,003 · naive 573,830` (plateaus ~90d) · Horizon: `1d 281,668/30.5% · 3d 353,123/35.9% · 7d 397,003/36.3%` (no skill past day 3) · Model size: `123M vs 209M: ≤0.6% MAE gain, worse short windows, bands 80% vs 76% — keep 123M (TIMESTRAL_MODEL)` · footer: `defaults 90d/3d · 445 MAE 7,155/29.9% · 22 MAE 341,052/36.1% · band coverage below nominal — reported, not hidden` | PLACEHOLDER: cards slide not yet produced — numbers final as written |
| 10 | 03:20–03:45 | 4 HUMAN DECISION | Dashboard → Proposals → d9f0f797 → Approve | type operator name, click Approve, watch decision steps light up; show CLI confirmation in output | dashboard run | `decision steps: gate → record (CLI TTY gate) → execute (dry run) → Langfuse trace` + `aot.events — append-only audit` | record live; approving d9f0f797 for real is fine (dry-run execute follows) |
| 11 | 03:45–04:03 | 5 EXECUTE | ClickHouse console: `SELECT id, ts, event FROM aot.events ORDER BY ts DESC LIMIT 10;` + decision Langfuse trace | show audit rows; cut to trace | clickhouse console + langfuse | `execute = dry run only · score = Langfuse (action_justified, band_coverage)` | record live; run AFTER shot 10 so events exist |
| 12 | 04:03–04:23 | 6 LEARN | Future-work diagram — `video/diagrams.html` (Diagram 1 already contains the dashed feedback loop ⑥ Learn + `FUTURE WORK` node); optionally Diagram 2 (sequence) as a second beat | hold 18 s, point at the loop arrow | video/diagrams.html (Mermaid + dark theme) | big badge added in edit: `FUTURE WORK — not built` + `score + aot.events → gap(real event, forecast) × operator decision → tune Timestral params + escalation threshold` | ✅ loop arrow is built into Diagram 1 (⑥ Learn subgraph, dashed) |
| 13 | 04:23–04:35 | — | Landing page https://luongnv.com/ahead-of-time/ full screen → end card | hold, then end card | browser (site) | `luongnv.com/ahead-of-time · github.com/luongnv89/ahead-of-time · Apache-2.0` + `Timestral · Mistral Large 4 · ClickHouse Cloud · Langfuse` | record live; end card PLACEHOLDER if not reusing deck title slide |

## Diagram sources — Mermaid syntax rendered by Pele (render in `video/diagrams.html`)

All diagrams are Mermaid-syntax source blocks rendered by **Pele** (pele.run) via
`video/diagrams.html` (standalone page, dark theme with the project palette: bg `#0f172a`,
accent `#38bdf8`, good `#4ade80`, warn `#fbbf24`, bad `#f87171`; Pele CDN
https://cdn.jsdelivr.net/npm/pele@1/dist/pele.global.js, mounted with `pele.mount()`).
The page was render-verified 2026-12-05 (headless Chrome: all three diagrams produce clean
SVGs, zero parse errors). Screen-record the page full-screen for shots 05 and 12; reuse it
on landing/deck for consistency. The theme is isolated in ONE `.pele` CSS-variable block in
diagrams.html — re-theme there only. Keep this section and the `<pre class="mermaid">`
blocks in diagrams.html in sync. Diagram 3 (system topology — where everything lives) is
also in diagrams.html: use it as the second beat of shot 05 alongside Diagram 1.

### Diagram 1 — 6-phase dataflow (shots 05 & 12) — `flowchart LR`

```mermaid
flowchart LR
    subgraph P1["① Collect"]
        ISC["SANS ISC feeds<br/>DShield daily counts<br/>21 ports"]
        FEED["feed_clickhouse.py<br/>cron 06:00 daily"]
        CH[("ClickHouse Cloud<br/>aot.attacks — 30,134 rows<br/>21 ports · 2023-01-01 → 2026-12-05<br/>aot.intel — 586k DShield rows")]
        ISC --> FEED --> CH
    end

    subgraph P2["② Forecast (triggered)"]
        WATCH["auto_forecast.py watcher<br/>cron */5 · data-triggered · idempotent<br/>20/20 fresh ports in 75s"]
        TS["Timestral forecast<br/>logged: aot.forecasts<br/>when · model · horizon · band"]
        CH -- "fresh data?" --> WATCH --> TS
    end

    subgraph P3["③ Prescribe"]
        ORCH["Mistral Large 4 agents<br/>Forecaster · Context · Decider<br/>ATT&CK re-verified via mitre-mcp"]
        PROP["proposal pending<br/>e.g. d9f0f797 · port 445<br/>raise_alert_level · 1.56× avg"]
        TS --> ORCH --> PROP
    end

    subgraph P4["④ Human decision"]
        GATE{{"Human gate<br/>approve / reject / answer<br/>TTY confirmation"}}
        AUDIT[("aot.events<br/>append-only audit")]
        PROP --> GATE --> AUDIT
    end

    subgraph P5["⑤ Execute &amp; score"]
        EXEC["execute — dry run only"]
        SCORE["score — Langfuse<br/>action_justified · band_coverage"]
        GATE -- approved --> EXEC --> SCORE
    end

    subgraph P6["⑥ Learn (future)"]
        LOOP["feedback loop — FUTURE WORK<br/>operator decision × measured gap<br/>(real event vs forecast)<br/>→ tune model &amp; thresholds"]
        SCORE -.-> LOOP
    end

    LOOP -. "next prescription" .-> TS

    LANG["Langfuse — trace of every agent step + 2 evals"]
    ORCH -. traced .-> LANG
    GATE -. traced .-> LANG
    SCORE -. scored .-> LANG
```

### Diagram 2 — proposal lifecycle (shots 06–11 companion) — `sequenceDiagram`

```mermaid
sequenceDiagram
    autonumber
    actor OP as Operator
    participant DB as Dashboard (127.0.0.1:8765)
    participant CLI as aot_agent_full.py
    participant CH as ClickHouse Cloud
    participant TML as Timestral
    participant LF as Langfuse

    OP->>DB: port 445 · ▶ Run forecast
    DB->>CLI: propose --port 445
    CLI->>CH: read history (21 series)
    CLI->>LF: trace start (Mistral Large 4)
    CLI->>TML: forecast · p10–p90 band
    CLI->>CH: log forecast → aot.forecasts
    CLI->>CLI: context (ATT&CK via mitre-mcp) + decide
    CLI-->>DB: proposal d9f0f797 pending (gate)
    DB-->>LF: view Langfuse trace link
    DB-->>OP: forecast overlaid on history chart
    OP->>DB: operator name · Approve
    DB->>CLI: approve d9f0f797 --by name (TTY gate)
    CLI->>CH: record decision → aot.events
    DB->>CLI: execute d9f0f797 (dry run)
    CLI->>LF: trace updated · score (action_justified)
    LF-->>OP: decision trace link
```

### Diagram 3 — system topology (where everything lives) — `flowchart TB`

```mermaid
flowchart TB
  subgraph SRC["Data sources"]
    ISC["ISC events API<br/>ports · vessels · ETA"]
  end
  subgraph CLOUD["ClickHouse Cloud"]
    METRICS[("aot.metrics")]
    EVENTS[("aot.events")]
    FORECASTS[("aot.forecasts")]
    PROPOSALS[("aot.proposals")]
  end
  subgraph AGENTS["Agents"]
    FEED["feed_clickhouse.py<br/>trigger watcher"]
    TS["Timestral-123M<br/>forecast"]
    ML["Mistral Large 4<br/>prescribe"]
  end
  subgraph OPS["Operator"]
    DASH["Dashboard console"]
    GATE{"Human approval<br/>gate"}
  end
  LF["Langfuse<br/>traces · scores"]
  ISC -->|ingest| FEED
  FEED --> METRICS
  METRICS --> TS
  TS --> FORECASTS
  FORECASTS --> ML
  ML --> PROPOSALS
  FORECASTS -->|history + forecast| DASH
  PROPOSALS -->|2-3 options| DASH
  DASH --> GATE
  GATE -->|approve + execute| EVENTS
  FEED -.-> LF
  TS -.-> LF
  ML -.-> LF
  DASH -.-> LF
```

Complements Diagram 1: Diagram 1 shows data FLOW over time (6 phases); Diagram 3 shows where
each piece LIVES (ISC → ClickHouse tables → agents → operator gate; Langfuse observes every step).

### Theme init — Pele (pele.run), isolated in diagrams.html — the only place to swap

Diagram sources are plain `<pre class="mermaid">` blocks (Mermaid 12 syntax). Pele renders them
to SVG at load:

```html
<script src="https://cdn.jsdelivr.net/npm/pele@1/dist/pele.global.js"></script>
```

```js
for (const el of document.querySelectorAll('pre.mermaid')) {
  try { pele.mount(el, el.textContent); }
  catch (e) { el.textContent = 'Diagram error: ' + e.message; }
}
```

```css
.pele {
  --pele-bg: #0f172a;
  --pele-fg: #E5E7EB;
  --pele-muted: #94A3B8;
  --pele-line: #6B7280;
  --pele-surface: #111827;
  --pele-surface-alt: #1F2937;
  --pele-border: #374151;
  --pele-accent: #38bdf8;
  --pele-error: #f87171;
}
```

## Recording notes

- Record order: 01–05 (static/easy) → 09 (slide) → 12 (slide) → then the live run 06 → 07 →
  08 → 10 → 11 (the decision must happen after the forecast run so d9f0f797 and its trace are
  fresh; shot 11 must follow shot 10 so the audit rows exist).
- Shot 06 is ~66–75 s of real time; time-lapse to ≤35 s in edit with a `×2` tag. Do NOT
  fake the step lights — they must be the real run.
- Shot 07: the Langfuse trace must be of the run from shot 06 (one coherent run), and the two
  graded beats (Scores tab, cost line) must survive the edit — they are marked "drop first if
  over time" only for length, not for content.
- Before recording shot 07: replace `MAE 346,855 · MAPE 35.4% · band 77% over 30 unseen dates` in row 07 with the actual figures
  from `benchmarks/holdout-report.md` (artifact may still be generating).
- Must NOT appear: `.env`, API keys, Langfuse/ClickHouse secret keys, project settings/org
  name, unrelated tabs, notifications, personal email, local paths with usernames.
