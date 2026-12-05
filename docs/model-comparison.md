# Timestral model comparison (port 23, 7-day forecast)

Measured 2026-12-05. Zero-shot Timestral (no fine-tuning, no covariates), all available history
(~1,400 days) as context, forecasting the next 7 days.

## Summary

| Question | Metric | 5M | 28M | 123M | 209M | Repeat last week |
|---|---|---|---|---|---|---|
| How wrong is it? | MAPE (average % error) | 30% | 30% | 30% | 30% | 56% |
| Is it better than a dumb guess? | MASE (error relative to copying last week; below 1 is better) | 0.69 | 0.69 | 0.69 | 0.69 | 1.00 |
| Can we trust its range? | Band coverage (target 80%) | 80% | 81% | 78% | 81% | — |
| Does it warn us of attacks? | Spikes flagged | 10/14 | 10/14 | 9/14 | 9/14 | 6/14 |
| How often does it cry wolf? | False alarms | 9/31 | 10/31 | 10/31 | 8/31 | 6/31 |
| What does it cost? | Speed (CPU, per forecast) | 0.07 s | 0.48 s | 1.56 s | 3.45 s | — |

**Takeaway:** all four sizes forecast equally well and clearly beat simple guessing, so the
fastest (5M) is the practical choice. Sudden attack waves stay hard to predict: Timestral warns
about 2 in 3 but underestimates how big they get, and about 1 in 3 calm weeks triggers a false
alarm. That is why a human approves every action.

- **MAPE 30%:** forecasts are typically off by about a third; copying last week is off by more than half.
- **MASE 0.69:** 31% less error than copying last week.
- **Coverage ~80%:** when the model says it is 80% sure, it is right about 80% of the time.
- **Spikes / false alarms:** a warning means "take a look", not "attack confirmed".
- **Speed:** the smallest model is 50x faster than the largest, with the same accuracy.

## Method

- **Data:** SANS ISC / DShield daily reports for port 23 (Telnet), `datasets/isc_port_23.csv`.
- **Test dates:** 45 as-of dates, every 4 days from 2026-06-02 to 2026-11-27 (31 calm weeks, 14 elevated).
- **Rolling origin:** on each date the model sees only data *before* that date and forecasts the next
  7 days; the forecast is scored against the real counts for those 7 days.
- **Elevated week:** actual 7-day peak > 1.5x the average of the previous 7 days.
  **Flagged:** forecast p90 peak > 1.5x that average (the agent's escalation rule).
- **Baselines:** "repeat last week" (seasonal naive) and "flat 7-day average".
- Every forecast is logged in `aot.forecasts` with model name and timestamp.

## Full metrics

| | 5M | 28M | 123M | 209M | Repeat last week | Flat 7-day avg |
|---|---|---|---|---|---|---|
| MAE (reports/day) | 298,554 | 295,049 | 294,581 | 293,050 | 470,722 | 398,566 |
| MAPE | 30.1% | 29.9% | 29.9% | 29.7% | 55.7% | 46.6% |
| Median APE | 27.2% | 27.0% | 27.4% | 26.5% | 46.6% | 34.2% |
| Bias | −7.7% | −8.1% | −7.6% | −8.4% | +11.1% | +11.1% |
| Band coverage (p10–p90) | 80.0% | 81.0% | 77.5% | 80.6% | — | — |
| Band width | 105% | 109% | 107% | 107% | — | — |
| WQL (lower is better) | 0.217 | 0.217 | 0.219 | 0.218 | 0.511 | 0.432 |
| MASE (lower is better) | 0.688 | 0.690 | 0.685 | 0.689 | 1.00 | 0.82 |
| Spikes flagged | 10/14 | 10/14 | 9/14 | 9/14 | 6/14 | 0/14 |
| False alarms | 9/31 | 10/31 | 10/31 | 8/31 | 6/31 | 0/31 |
| Dates with best WQL | 13 | 8 | 11 | 13 | — | — |

Paired bootstrap 95% intervals of the WQL difference against 123M all include zero
(5M: [−0.0066, +0.0028], 28M: [−0.0046, +0.0015], 209M: [−0.0048, +0.0023]): the sizes are tied.

By regime: calm weeks MAPE ~26–27%, coverage 84–89%; elevated weeks MAPE ~37%, coverage 62–64%,
bias about −37% (every size under-forecasts new scan waves: 1.4–1.9x predicted vs 3–6x actual).

## History window (Timestral-123M)

| History | MAPE | Band coverage | WQL | Spikes flagged | False alarms |
|---|---|---|---|---|---|
| 1 day | 47.9% | 0% (no band) | 0.42 | 3/14 | 1/31 |
| 3 days | 64.6% | 73% | 0.37 | 8/14 | 20/31 |
| 5 days | 44.4% | 75% | 0.29 | 10/14 | 16/31 |
| 7 days | 41.0% | 77% | 0.27 | 10/14 | 16/31 |
| **All (~1,400 days)** | **29.9%** | 77% | **0.22** | 9/14 | **10/31** |

All history is best on every accuracy measure (best WQL on 29/45 dates). Short windows flag more
spikes only because their bands are wider (155% vs 107% of volume). Timestral reads history in
32-day patches, so windows under 32 days are mostly padding. The 1–5 day windows bypass the agent's
7-day minimum-history guard and were run with a copy of `forecast()` in the experiment script.
Medium windows (30–365 days) were not tested.

## Metric definitions

- **MAE:** mean absolute error of the median forecast, in reports/day.
- **MAPE / median APE:** mean (or median across dates) of |error| / actual.
- **Bias:** mean signed error / mean actual (negative = under-forecast).
- **Band coverage:** share of actual days inside the p10–p90 band (target 80%).
- **Band width:** mean (p90 − p10) / mean actual.
- **WQL:** weighted quantile (pinball) loss over p10/p50/p90, divided by actual volume.
- **MASE:** MAE / MAE of "repeat last week" on the same 7 days (a relative MAE).

## Caveats

- One port, 45 dates, 14 elevated weeks: indicative, not conclusive.
- Consecutive test windows overlap by 3 days, so dates are not fully independent.
- Timestral's pretraining data is unknown; if it included public DShield series, scores may be optimistic.

## Reproduce

```bash
source .venv/bin/activate && python aot_agent_full.py load
PYTHONPATH=. WINDOWS=0 TIMESTRAL_MODEL=mistralai/Timestral-5M python scripts/forecast_experiment.py 23 out.csv
```

Raw per-date results are in `docs/results/` (one row per as-of date and model; the `model` column
reads `timestral` for every size, the size is in the file name; `history` 0 = all history, −1 = baseline).
