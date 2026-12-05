# Timestral model-size benchmark: 123M (default) vs 209M

Backtest comparison of `mistralai/Timestral-123M` (current default, selected via
`TIMESTRAL_MODEL` in `aot_agent_full.py`) against `mistralai/Timestral-209M`
(available on HuggingFace; the largest checkpoint in the family — sizes are 5M / 28M / 123M / 209M).

- Script: `scripts/experiment_model_size.py` (new; existing experiment scripts untouched)
- Raw results: `benchmarks/model-size-results.json`, `benchmarks/cross-port-results.json`
- Method: identical to `experiment_history_window.py` / `experiment_horizon.py` — same ClickHouse
  series, same as-of dates, same median/p10/p90 scoring (MAE, MAPE, p10–p90 band coverage).
  123M numbers reproduce the recorded baselines exactly, so all deltas are apples-to-apples.

Port 23 (Telnet), 30 as-of dates 2026-10-30 .. 2026-11-28 (24 fully-scorable dates for 7d horizon).

## History-window sweep (horizon 7d)

| window | 123M MAE | 209M MAE | Δ MAE | 123M MAPE | 209M MAPE | 123M band | 209M band | 123M s/call | 209M s/call |
|-------:|---------:|---------:|------:|----------:|----------:|----------:|----------:|------------:|------------:|
| 7d     | 587,316  | 583,509  | −0.6% | 64.1%     | 63.9%     | 76%       | **80%**   | 0.12        | 0.14        |
| 14d    | 509,639  | 546,291  | +7.2% | 50.9%     | 55.7%     | 79%       | 75%       | 0.09        | 0.16        |
| 30d    | 456,511  | 475,560  | +4.2% | 46.6%     | 49.9%     | 74%       | 70%       | 0.10        | 0.15        |
| 60d    | 412,660  | 410,516  | −0.5% | 41.7%     | 42.0%     | 75%       | 73%       | 0.09        | 0.14        |
| 90d    | 405,596  | 403,371  | −0.5% | 39.9%     | 39.4%     | 76%       | 78%       | 0.10        | 0.21        |
| 180d   | 413,072  | 412,575  | −0.1% | 41.0%     | 40.2%     | 74%       | 74%       | 0.10        | 0.15        |
| 365d   | 403,342  | 403,471  | +0.0% | 37.8%     | 37.1%     | 76%       | 77%       | 0.09        | 0.15        |
| full (1,435d) | **397,003** | **396,646** | −0.1% | 36.3% | 35.9% | 76% | **80%** | 0.12 | 0.26 |

Naive baseline (repeat last day): MAE 573,830.

## Horizon sweep (full history)

| horizon | 123M MAE | 209M MAE | Δ MAE | 123M MAPE | 209M MAPE | 123M band | 209M band | 123M s/call | 209M s/call |
|--------:|---------:|---------:|------:|----------:|----------:|----------:|----------:|------------:|------------:|
| 1d | 281,668 | 281,009 | −0.2% | 30.5% | 30.1% | 80% | 83% | 0.13 | 0.23 |
| 3d | 353,123 | 354,732 | +0.5% | 35.9% | 35.8% | 76% | 80% | 0.11 | 0.24 |
| 7d | 397,003 | 396,646 | −0.1% | 36.3% | 35.9% | 76% | 80% | 0.11 | 0.22 |

## Cross-port sanity check (best config: 90d window / 3d horizon)

| port | 123M MAE | 209M MAE | Δ MAE | 123M MAPE | 209M MAPE | 123M band | 209M band | 123M s/call | 209M s/call |
|------|---------:|---------:|------:|----------:|----------:|----------:|----------:|------------:|------------:|
| 445 (SMB) | 7,681  | 7,653  | −0.4% | 27.7% | 27.8% | 88% | 89% | 0.10 | 0.14 |
| 22 (SSH)  | 323,869 | 313,299 | −3.3% | 33.3% | 32.3% | 89% | 89% | 0.11 | 0.15 |

## Wall-clock cost

- **Load time** (once per process): 123M ≈ 1.1–1.7 s, 209M ≈ 2.1–4.3 s (both cached after first download).
- **Per forecast call** (single univariate series, ≤ full history): 123M ≈ 0.09–0.13 s,
  209M ≈ 0.14–0.26 s — roughly **1.5–2× slower**, but still negligible (sub-second) for the
  agent's 7-port forecast fan-out (worst case ~2 s total added).

## Findings

1. **Point accuracy is a wash.** 209M beats 123M on MAE by ≤0.6% in the good configs
   (full history: −357 records ≈ −0.1%; 90d: −0.5%) and is *worse* on short windows
   (14d +7.2%, 30d +4.2%). The 90d/3d cross-port check shows the only notable win
   (port 22, −3.3%), likely noise at this sample size.
2. **Prediction bands are consistently better calibrated.** 209M's p10–p90 band coverage is
   ~4 points closer to nominal at full history (80% vs 76% for 80% nominal) and 78% vs 76% at
   90d. This matters directly for the DECIDER agent, which escalates on the p90 peak.
3. **Errors plateau for both models** at ~90d of history / day 3 of horizon — the bigger
   model does not extend usable memory or horizon.
4. Both models crush the naive repeat-last-day baseline (396k vs 574k MAE), so the model
   choice is second-order vs the history/horizon choices already validated.

## Recommendation

**Keep `mistralai/Timestral-123M` as the default.** The 209M model is not materially more
accurate (≤0.6% MAE, sometimes worse), so it is not worth swapping the default for accuracy
reasons. The one honest argument for 209M is better-calibrated p10/p90 bands (+4 pts coverage
at nominal), which could reduce false-alarm escalation; if the team cares about that, it can be
tried via `TIMESTRAL_MODEL=mistralai/Timestral-209M` (the code path already supports it, and
the latency penalty is <0.15 s per call). Neither choice changes the qualitative conclusions
from the history-window and horizon sweeps: use ~90d–full history and a short (1–3d) horizon.