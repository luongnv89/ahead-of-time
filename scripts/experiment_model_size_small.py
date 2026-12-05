"""Model-size sweep for the SMALL checkpoints: Timestral-5M and Timestral-28M.

Same protocol as scripts/experiment_model_size.py (identical data, as-of dates,
series construction and scoring), extended with:
  - --models flag (default 5M 28M; 123M supported via --models 123M)
  - --out path (default benchmarks/model-size-small-results.json)
  - --cross-port section: ports 445 and 22, 90d window, 3d horizon,
    same 28-date convention as benchmarks/cross-port-results.json
  - model load times recorded in results["seconds"]

Run: .venv/bin/python scripts/experiment_model_size_small.py [--models 5M 28M]
Partial results are flushed after every window/horizon/port.
"""
import argparse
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

parser = argparse.ArgumentParser()
parser.add_argument("--models", nargs="+", default=["5M", "28M"],
                    choices=["5M", "28M", "123M", "209M"])
parser.add_argument("--out", default=os.path.join(REPO, "benchmarks", "model-size-small-results.json"))
parser.add_argument("--skip-cross-port", action="store_true")
args = parser.parse_args()

LOAD_TIMES = {}

HF_IDS = {
    "5M": "mistralai/Timestral-5M",
    "28M": "mistralai/Timestral-28M",
    "123M": "mistralai/Timestral-123M",
    "209M": "mistralai/Timestral-209M",
}
MODELS = {label: HF_IDS[label] for label in args.models}

PORT = 23
WINDOWS = [7, 14, 30, 60, 90, 180, 365, 0]  # 0 = full history
HORIZONS = [1, 3, 7]
N_DATES = 30
OUT = args.out

models = {}
for label, name in MODELS.items():
    t0 = time.time()
    models[label] = TimestralForecaster.from_pretrained(name)
    LOAD_TIMES[label] = time.time() - t0
    print(f"loaded {label} ({name}) in {LOAD_TIMES[label]:.1f}s", file=sys.stderr)

# filled lazily; kept module-level so flush() works before data loads
results = {"port": PORT, "history": {}, "horizon": {}, "seconds": {}, "cross_port": {}}

def flush():
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        json.dump(results, f, indent=2)

# ---- shared data helpers (identical to experiment_model_size.py) ----
def load_data(port, max_h):
    last = m.rows(f"SELECT toString(max(date)) AS d FROM aot.attacks WHERE port = {port} AND date < today()")[0]["d"]
    end = date.fromisoformat(last) - timedelta(days=max_h - 1)
    start = end - timedelta(days=N_DATES - 1)
    series = m.rows(f"SELECT toString(date) AS date, records FROM aot.attacks WHERE port = {port} AND date <= '{end}' ORDER BY date")
    by_date = {r["date"]: int(r["records"]) for r in series}
    all_days = [r["date"] for r in series]
    all_vals = np.array([int(r["records"]) for r in series], dtype=float)
    return by_date, all_days, all_vals, start, end

def window_series(all_days, all_vals, as_of, win):
    idx = [i for i, d in enumerate(all_days) if d < as_of]
    if win:
        idx = idx[-win:]
    return np.array([all_vals[i] for i in idx], dtype=float)

def actuals(by_date, as_of, h):
    out = []
    d = date.fromisoformat(as_of)
    for i in range(h):
        out.append(by_date.get(str(d + timedelta(days=i)), None))
    return out

def run_sweep(dates_iter, get_series, h, section, key, data):
    by_date, all_days, all_vals = data
    for mlabel in MODELS:
        model = models[mlabel]
        maes, apes, covers, n = [], [], [], 0
        secs = []
        for as_of, act in dates_iter:
            y = get_series(as_of)
            if len(y) < max(h, 3) or any(a is None for a in act):
                continue
            t0 = time.time()
            fc = model.forecast(y, prediction_length=h)
            secs.append(time.time() - t0)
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
        print(f"{mlabel} {str(label):>6} h={h} MAE {mae:>12} MAPE {mape:>7} band {band:>5} n={rec['n']:>3} {sec}s/call", flush=True)

def date_iter(start, end):
    out = []
    d = start
    while d <= end:
        out.append(str(d))
        d += timedelta(days=1)
    return out

# ---- main sweeps on port 23 ----
by_date, all_days, all_vals, start, end = load_data(PORT, max(HORIZONS))
results["port"] = PORT
results["start"] = str(start)
results["end"] = str(end)

print(f"port {PORT} ({m.PORTS.get(PORT)}), {N_DATES} as-of dates {start} .. {end}", flush=True)

print("\n== history sweep (horizon 7d) ==")
for win in WINDOWS:
    di = [(a, actuals(by_date, a, 7)) for a in date_iter(start, end)]
    run_sweep(di, lambda as_of, w=win: window_series(all_days, all_vals, as_of, w), 7, "history", win,
              (by_date, all_days, all_vals))

# naive baseline (repeat last value), horizon 7, full history
maes = []
for as_of in date_iter(start, end):
    y = window_series(all_days, all_vals, as_of, 0)
    act = actuals(by_date, as_of, 7)
    if len(y) < 7 or any(a is None for a in act):
        continue
    maes.append(np.mean([abs(y[-1] - a) for a in act]))
results["naive_mae_7d_full"] = float(np.mean(maes)) if maes else None
flush()
print(f"naive (repeat last day) MAE {np.mean(maes):,.0f}")

print("\n== horizon sweep (full history) ==")
for h in HORIZONS:
    di = [(a, actuals(by_date, a, h)) for a in date_iter(start, end)]
    run_sweep(di, lambda as_of: window_series(all_days, all_vals, as_of, 0), h, "horizon", h,
              (by_date, all_days, all_vals))

# ---- cross-port check: ports 445 + 22, 90d window, 3d horizon, 28 dates ----
if not args.skip_cross_port:
    print("\n== cross-port check (90d window, 3d horizon, 28 dates) ==")
    for port in (445, 22):
        bd, ad, av, st, en = load_data(port, 3)
        # exact 28-date window ending at `end` (matches the original cross-port run)
        dates = [str(en - timedelta(days=i)) for i in range(27, -1, -1)]
        di = [(a, actuals(bd, a, 3)) for a in dates]
        run_sweep(di, lambda as_of: window_series(ad, av, as_of, 90), 3, "cross_port", f"{port}",
                  (bd, ad, av))

# ---- wall clock summary ----
results["seconds"] = {
    f"load_{label}": LOAD_TIMES[label] for label in MODELS
} if LOAD_TIMES else {}
flush()
print(f"\nwrote {OUT}")