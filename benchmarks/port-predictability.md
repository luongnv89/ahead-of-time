# Why some ports forecast well and others don't

Cross-port follow-up to the history-window / horizon sweeps (`scripts/experiment_history_window.py`,
`scripts/experiment_horizon.py`) and to `model-size-benchmark.md`. Those sweeps were run on port 23;
the model-size cross-port check covered 445 and 22 only. This note adds the hard ports (80, 3389),
looks at *why* accuracy differs by port, and lists suggestions for the team to discuss.

All numbers: Timestral-123M, 30 as-of dates 2026-10-30 .. 2026-11-28 (24 scorable dates at 7d),
each forecast sees only data before its as-of. No LLM involved.

## TL;DR

- **Predictable ports are dominated by steady background traffic; unpredictable ports are dominated
  by a few actors switching on and off.** Timestral only sees past daily counts, so it can follow
  the first but cannot anticipate the second.
- Forecast quality ranks exactly like volatility: **SMB 445 > SSH 22 ≈ Telnet 23 ≫ HTTP 80 > RDP 3389.**
- On **RDP, Timestral loses to the naive "same as yesterday" baseline.** Avoid it in the demo.
- **90d history is not the best window on any of the 5 ports**; full history (or 365d) is equal or
  better everywhere. Suggest changing the default back to full history (`history_days: 0`).
- "Spikes follow newly published vulnerabilities" is **not** supported by the data. Don't claim it.

## 1. Benchmarks on 5 ports

### History window (7d horizon, MAPE)

| Port | 7d | 30d | **90d** (current default) | 365d | full | naive MAE vs full MAE |
|---|---|---|---|---|---|---|
| 23 Telnet | 64.1% | 46.6% | 39.9% | 37.8% | **36.3%** | 573,830 vs 397,003 (Timestral −31%) |
| 22 SSH | 35.6% | 36.4% | 37.7% | **35.4%** | 36.1% | 447,977 vs 341,052 (−24%) |
| 445 SMB | 35.6% | **28.9%** | 29.4% | 30.1% | 29.9% | 10,474 vs 7,155 (−32%) |
| 80 HTTP | 120.1% | 127.3% | **138.6%** | 95.5% | **91.5%** | 356,633 vs 297,758 (−17%) |
| 3389 RDP | 191.3% | 161.7% | 163.9% | **141.4%** | 145.6% | **126,641 vs 144,595 (Timestral +14%, loses)** |

- Port 23 reproduces the deck's slide-7 numbers exactly.
- On HTTP, 90d is the worst of the long windows (139% vs 92% for full).
- Speaker notes say "full beats ninety days by less than one percent": true for MAE on port 23 (2%),
  not for MAPE (36.3% vs 39.9%). Worth rewording before a judge reads the table.

### Horizon (full history, MAPE)

| Port | 1d | 3d | 7d |
|---|---|---|---|
| 23 Telnet | 30.5% | 35.9% | 36.3% |
| 22 SSH | 32.6% | 36.0% | 36.1% |
| 445 SMB | 29.6% | 30.2% | 29.9% |
| 80 HTTP | 72.6% | 86.8% | 91.5% |
| 3389 RDP | 59.3% | 88.2% | 145.6% |

- 1 day is always best. 3d vs 7d barely differs on 23 / 22 / 445; it clearly helps only on 3389 and 80.
- Port 23 error by forecast day (7d forecast): day 1 309k, day 2 392k, day 3 429k, days 4–7 399k–424k.
  Most of the skill is in day 1; error is near its plateau by day 2.
- A 3-day horizon is still a fine product choice, but the argument is "shorter is more honest",
  not "7 days is much worse".

## 2. What the data says about each port

Stats over 2026-06-01 .. 2026-12-04:

| Port | MAPE (full) | Mean reports/day | Volatility (CV) | Spike days (>2× 30d median) | Drop days (<½ median) | Level shift (last 90d ÷ last 365d) | Sources per report | Weekday variation |
|---|---|---|---|---|---|---|---|---|
| 445 SMB | ~30% | 30,300 | 0.36 | 1.6% | 3.2% | 0.90 | 0.23 | 0.12 |
| 22 SSH | ~36% | 1,314,233 | 0.47 | 2.1% | 1.6% | 1.16 | 0.014 | 0.08 |
| 23 Telnet | ~36% | 816,306 | 0.83 | 11.2% | 1.6% | 1.85 | 0.028 | 0.09 |
| 80 HTTP | ~92% | 1,258,381 | 1.03 | 16.6% | **15.0%** | 1.58 | 0.021 | 0.11 |
| 3389 RDP | ~146% | 61,469 | **1.23** | 8.6% | 1.6% | 1.63 | 0.071 | 0.13 |

CV = standard deviation ÷ mean. Weekday variation = CV of the 7 day-of-week averages.

## 3. Explanations: what the evidence supports

1. **Volatility explains the ranking.** *(strong)* The forecast ranking matches the CV ranking
   one-for-one. The model isn't failing at random; it fails where the series is erratic.
2. **Erratic behaviour comes from actors starting/stopping, not broken sensors.** *(strong for HTTP,
   untested on the other ports)* On HTTP's 29 drop days, reports fell to **33%** of normal while
   honeypots hit (`targets`) stayed at **92%** and distinct attackers (`sources`) at **86%**. Same
   attackers, same sensors, ~60% less volume each, i.e. a few high-volume scanners paused while the long
   tail continued. 16 of the 29 drops are in November, including one 10-day run. Only ~2 of 20 other
   ports drop on those days (0.6 on a typical day), so it is mostly HTTP-specific.
3. **No calendar pattern to learn.** *(strong)* Weekday variation is only 8–13% on every port. Bots
   don't keep office hours, so the model's only signal is the recent level. It follows changes, it
   can't foresee them.
4. **The baseline itself is moving on the bad ports.** *(moderate)* Telnet, HTTP and RDP run 58–85%
   above their yearly level, while SMB and SSH are near it (0.90, 1.16). No fixed history window fits
   a moving baseline, which may be why the best window differs by port.

## 4. Explanations the data does not support

- **"Spikes follow newly published vulnerabilities."** Spike waves were matched to CISA KEV
  (Known Exploited Vulnerabilities) entries added in the previous 7 days, using port-related keywords:

  | Port | Spike waves | After a related KEV entry | Chance level | Verdict |
  |---|---|---|---|---|
  | 3389 RDP | 5 | 0 | 4% | no link |
  | 22 SSH | 2 | 0 | 4% | no link |
  | 445 SMB | 3 | 0 | 0% | no link |
  | 23 Telnet | 6 | 2 (mid-Sept wave, after MikroTik RouterOS entries) | 13% | weak hint, tiny sample |
  | 80 HTTP | 20 | 16 | 87% | untestable: a web KEV entry lands almost every week |

  Caveat: KEV lists a CVE once exploitation is confirmed, often after scanning starts. A fair test
  would use exploit / PoC publication dates.
- **"More distinct attackers → more predictable."** Only partly. SMB has the most sources per report and
  is the most predictable, but SSH has very few and is still predictable (huge, steady brute-force volume).

## 5. Caveats

- One month, 5 ports, one big scan wave (9–15 Nov) inside the window: the exact ranking could change
  in another period.
- Backtest windows overlap, so dates are not independent. Differences of a few points (e.g. 30d vs 90d
  on SMB, 74% vs 76% coverage) are noise.
- MAPE punishes drop days much harder than spike days (it divides by a small actual), which inflates
  HTTP's number more than its real forecast quality warrants.
- Why RDP is worst is still a hypothesis (low volume → sensitive to any single actor); its drops and
  spikes weren't analysed the way HTTP's were.

## 6. Suggestions for the team

1. **Default `history_days` → 0 (full history).** Never worse than 90d on these 5 ports, much better
   on HTTP. If 90d stays, cite the cross-port numbers, not port 23 alone. (The model-size benchmark
   also lists "~90d–full" as acceptable; full is the safer end of that range.)
2. **Don't demo port 3389**, or show it on purpose as "where the model has no skill and the agent should ask".
3. **Fix the speaker-notes sentence** about full vs 90d ("less than one percent" holds for MAE only).
4. **Pitch story, backed by data:** *"Background worm and brute-force traffic is forecastable;
   Timestral beats the naive baseline by 24–32% on SMB, SSH and Telnet. Traffic driven by a few large
   scanners switching on and off is not: that's an attacker's decision, invisible in the history. We
   measured where the model has skill, and the agent asks a human exactly where it doesn't."*
   Drop any "spikes follow new CVEs" claim.
5. **Product idea: heavy-hitter signal.** Track reports per attacker (`records / sources`) in the
   context agent. A sudden change flags a big scanner starting or stopping. Cheap: it's already in
   `aot.attacks`.
6. **Product idea: per-port confidence.** Lower the decider's confidence (or bias towards `ask_human`)
   on ports with high recent volatility, e.g. a 90-day CV above ~0.8.
7. **Possible next experiments:** rerun the sweeps on a calm month; analyse RDP drops/spikes like HTTP;
   try `sources` as a covariate for Timestral on 23 / 3389; test spikes against exploit/PoC dates.

## Reproduce

```bash
# benchmarks (Timestral only, ~10 s per run, no LLM credit)
for p in 23 22 445 80 3389; do
  .venv/bin/python scripts/experiment_history_window.py $p
  .venv/bin/python scripts/experiment_horizon.py $p
done
```

Section 2 stats come from `datasets/isc_port_*.csv` (2026-06-01 .. 2026-12-04) with pandas: CV of
daily `records`; spike/drop = `records` above 2× / below 0.5× its 30-day rolling median; level shift =
mean of the last 90 days ÷ mean of the last 365 days; sources per report = median of `sources / records`.
Section 4 uses the CISA KEV JSON feed
(`https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json`), entries
added 2026-05-01 .. 2026-12-04, matched by keyword per port.
