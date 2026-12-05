"""Model-size sweep: default Timestral-123M vs Timestral-209M.

Re-runs the exact backtests of experiment_history_window.py (history window
sweep, 7d horizon) and experiment_horizon.py (horizon sweep, full history)
with BOTH models on identical as-of dates, identical series and identical
scoring, so numbers are directly comparable. Also times each forecast call.

Run: .venv/bin/python scripts/experiment_model_size.py [port]
Results JSON is written to benchmarks/model-size-results.json (partial results
are flushed after every window/horizon so nothing is lost on interruption).
"""
import importlib.util
import json
import os
import sys
import time
from datetime import date, timedelta

import numpy as np

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(REPO)
os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
spec = importlib.util.spec_from_file_location("aot", os.path.join(REPO, "aot_agent_full.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

from timestral import TimestralForecaster

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 23
WINDOWS = [7, 14, 30, 60, 90, 180, 365, 0]  # 0 = full history (history sweep)
HORIZONS = [1, 3, 7]
N_DATES = 30
MODELS = {
    "123M": os.environ.get("TIMESTRAL_MODEL_BASE", "mistralai/Timestral-123M"),
    "209M": os.environ.get("TIMESTRAL_MODEL", "mistralai/Timestral-209M"),
}
OUT = os.path.join(REPO, "benchmarks", "model-size-results.json")

models = {}
for label, name in MODELS.items():
    t0 = time.time()
    models[label] = TimestralForecaster.from_pretrained(name)
    print(f"loaded {label} ({name}) in {time.time()-t0:.1f}s", file=sys.stderr)

# ---- shared data (identical to the existing experiment scripts) ----
last = m.rows(f"SELECT toString(max(date)) AS d FROM aot.attacks WHERE port = {PORT} AND date < today()")[0]["d"]
max_h = max(HORIZONS)
end = date.fromisoformat(last) - timedelta(days=max_h - 1)
start = end - timedelta(days=N_DATES - 1)

series = m.rows(f"SELECT toString(date) AS date, records FROM aot.attacks WHERE port = {PORT} AND date <= '{end}' ORDER BY date")
by_date = {r["date"]: int(r["records"]) for r in series}
all_days = [r["date"] for r in series]
all_vals = np.array([int(r["records"]) for r in series], dtype=float)

def window_series(as_of, win):
    idx = [i for i, d in enumerate(all_days) if d < as_of]
    if win:
        idx = idx[-win:]
    return np.array([all_vals[i] for i in idx], dtype=float)

def actuals(as_of, h):
    out = []
    d = date.fromisoformat(as_of)
    for i in range(h):
        out.append(by_date.get(str(d + timedelta(days=i)), None))
    return out

results = {"port": PORT, "start": str(start), "end": str(end), "history": {}, "horizon": {}, "seconds": {}}

def flush():
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        json.dump(results, f, indent=2)

def run_sweep(dates_iter, get_series, h_fn, section, key):
    """Generic scorer mirroring the existing scripts exactly."""
    for mlabel in MODELS:
        model = models[mlabel]
        maes, apes, covers, n = [], [], [], 0
        secs, calls = [], 0
        for as_of, act in dates_iter:
            y = get_series(as_of)
            h = h_fn()
            if len(y) < max(h_fn(), 3) or any(a is None for a in act):
                continue
            t0 = time.time()
            fc = model.forecast(y, prediction_length=h)
            secs.append(time.time() - t0); calls += 1
            med = np.asarray(fc.median).reshape(-1, h)[0, :h]
            lo = np.asarray(fc.quantile(0.1)).reshape(-1, h)[0, :h]
            hi = np.asarray(fc.quantile(0.9)).reshape(-1, h)[0, :h]
            errs = [abs(float(med[i]) - act[i]) for i in range(h)]
            ape = [abs(float(med[i]) - act[i]) / act[i] for i in range(h) if act[i]]
            cov = sum(1 for i in range(h) if lo[i] <= act[i] <= hi[i]) / h
            maes.append(np.mean(errs))
            apes.append(np.mean(ape) if ape else 0)
            covers.append(cov); n += 1
        rec = {
            "mae": float(np.mean(maes)) if maes else None,
            "mape": float(np.mean(apes)) if apes else None,
            "band": float(np.mean(covers)) if covers else None,
            "n": n,
            "sec_per_call": float(np.mean(secs)) if secs else None,
            "sec_total": float(np.sum(secs)) if secs else None,
        }
        results[section][f"{key}|{mlabel}"] = rec
        flush()
        label = "full" if key == 0 else key
        mae = f"{rec['mae']:,.0f}" if rec["mae"] is not None else "-"
        mape = f"{rec['mape']:.1%}" if rec["mape"] is not None else "-"
        band = f"{rec['band']:.0%}" if rec["band"] is not None else "-"
        sec = f"{rec['sec_per_call']:.2f}" if rec["sec_per_call"] is not None else "-"
        print(f"{mlabel} {str(label):>6} h={h_fn()} MAE {mae:>12} MAPE {mape:>7} band {band:>5} n={rec['n']:>3} {sec}s/call", flush=True)

print(f"port {PORT} ({m.PORTS.get(PORT)}), {N_DATES} as-of dates {start} .. {end}", flush=True)

# ---- history sweep: horizon 7, window varies (same dates as experiment_history_window.py) ----
print("\n== history sweep (horizon 7d) ==")
for win in WINDOWS:
    dates_iter = []
    d = start
    while d <= end:
        as_of = str(d)
        dates_iter.append((as_of, actuals(as_of, 7)))
        d += timedelta(days=1)
    run_sweep(dates_iter,
              lambda as_of, w=win: window_series(as_of, w),
              lambda: 7, "history", win)

# ---- naive baseline (repeat last value), horizon 7, full history ----
maes = []
d = start
while d <= end:
    as_of = str(d)
    y = window_series(as_of, 0)
    act = actuals(as_of, 7)
    if len(y) < 7 or any(a is None for a in act):
        d += timedelta(days=1); continue
    maes.append(np.mean([abs(y[-1] - a) for a in act]))
    d += timedelta(days=1)
results["naive_mae_7d_full"] = float(np.mean(maes)) if maes else None
flush()
print(f"naive (repeat last day) MAE {np.mean(maes):,.0f}")

# ---- horizon sweep: full history, horizon varies (same dates as experiment_horizon.py) ----
print("\n== horizon sweep (full history) ==")
for h in HORIZONS:
    dates_iter = []
    d = start
    while d <= end:
        as_of = str(d)
        dates_iter.append((as_of, actuals(as_of, h)))
        d += timedelta(days=1)
    run_sweep(dates_iter,
              lambda as_of: window_series(as_of, 0),
              lambda hh=h: hh, "horizon", h)

print(f"\nwrote {OUT}")