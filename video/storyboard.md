# Ahead of Time — Demo video storyboard (shot list)

Cap: 300 s. Screen recording at 1920×1080, 30 fps. One clip per segment: `video/clips/01.*` … `video/clips/10.*`.
Recorder: macOS Cmd+Shift+5 (OS recorder — the app is a CLI + browser trace, no Playwright needed). Voice: own voice (team.md default).
Before recording: do-not-disturb on, hide dock, close unrelated tabs/browser windows, terminal font ≥ 20 pt, no API keys or `.env` visible.

| # | Time | Screen | Action (what to do on camera) | Data shown | Must NOT appear |
|---|---|---|---|---|---|
| 01 | 00:00–00:10 | Terminal — decider output of proposal d81bdcc1 | Show the ask_human decision block; scroll slowly to the question | p90 670,108 vs 514,846 avg; the stop-and-ask question | API keys, `.env`, Langfuse secret keys, personal email |
| 02 | 00:10–00:25 | Dashboard (dashboard/index.html) or static shot of the data | Open the dashboard, let the scan-wave chart sit on screen ~8 s | 21 port series; DShield daily counts | Unrelated browser tabs, notifications, personal mail |
| 03 | 00:25–00:55 | Terminal, clean prompt in `ahead-of-time/` | Type the propose command, hit Enter, let the first output lines appear | `python aot_agent_full.py propose --port 23 --as-of 2026-09-08` | Command history with secrets; MISTRAL_API_KEY in shell prompt |
| 04 | 00:55–01:30 | Browser — Langfuse trace of THIS run | Open the trace; show orchestrator span → 3 child spans; hover latency + token usage | Trace id, per-span latency, ~2–6k input / 1.6–3.4k output tokens | Langfuse project settings, org name, other projects, any secret in URLs |
| 05 | 01:30–02:15 | Terminal (SQL) then forecast output | Show the ClickHouse intensity SQL output; then the Timestral forecast block with band | SQL over 21 series; p10–p90 band, horizon | Other ClickHouse credentials; local paths with usernames |
| 06 | 02:15–03:05 | Terminal — the decision block | Scroll to the prescription: threshold math, then the ask_human question + 3 techniques + geo/ASN context | 670,108 vs 514,846 (1.3× vs 1.25×); T1110/T1595/T1046; BG/RU/US ASNs | Anything not in the proposal output |
| 07 | 03:05–03:45 | Terminal — holdout eval output | Run/show `eval --port 23 --holdout --days 30`; scroll to MAE/MAPE/coverage lines, then the Nov 9–15 miss lines | MAE 346,855/day; MAPE 35.4%; coverage 77%; peak 3,748,789 miss | Other ports' eval results (confusing), stale numbers |
| 08 | 03:45–04:20 | Terminal — approval gate | Type `approve d81bdcc1` to show the typed-confirmation prompt; then `execute d81bdcc1` dry-run output | approval prompt; dry-run marker | Actually approving a live action; any real credential |
| 09 | 04:20–04:45 | Slide 4 of the deck (architecture, full screen) | Open deck.html#4; let it sit; optionally pan to the sponsor labels | Orchestrator/Forecaster/Context/Decider; Mistral Large 4, Timestral, ClickHouse, Langfuse on screen | Browser UI chrome, bookmarks bar |
| 10 | 04:45–04:55 | Slide 8 of the deck (repo + close) | Open deck.html#8; hold on the repo link | github.com/luongnv89/ahead-of-time; Apache-2.0 | Draft/private repo links |

## Recording notes
- Segment 01 doubles as the hook: record the decider block FIRST, then the rest; the same block reappears in 06.
- Segment 04: the Langfuse trace must be of the run recorded in segments 03–06 (one coherent run, not a different proposal).
- Segment 08: showing the approval *prompt* is enough; do not complete an approval on camera for a proposal you don't want acted on (execute is dry-run anyway).
- If a segment's command output scrolls too fast, re-run with `--offline` plumbing where allowed, or scroll the finished output in a pager (`less -R`).
- Voice-over: own voice, one file per segment `video/audio/NN.wav`, recorded after all clips exist.