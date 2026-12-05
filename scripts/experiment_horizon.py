"""Compare forecast quality by horizon: H=3 vs H=7 (and H=1 for reference).

Same backtest as experiment_history_window.py: for each as-of date, forecast the
next H days with Timestral (full history), then score each forecast day against
the actual. A 3-day forecast is only judged on its 3 days; the 7-day forecast on
its 7 days. Run: .venv/bin/python scripts/experiment_horizon.py [port]
"""
import importlib.util
import os
import sys
from datetime import date, timedelta

import numpy as np

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(REPO)
spec = importlib.util.spec_from_file_location("aot", os.path.join(REPO, "aot_agent_full.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

from timestral import TimestralForecaster

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 23
HORIZONS = [1, 3, 7]
N_DATES = 30

model = TimestralForecaster.from_pretrained(os.environ.get("TIMESTRAL_MODEL", "mistralai/Timestral-123M"))

last = m.rows(f"SELECT toString(max(date)) AS d FROM aot.attacks WHERE port = {PORT} AND date < today()")[0]["d"]
max_h = max(HORIZONS)
end = date.fromisoformat(last) - timedelta(days=max_h - 1)
start = end - timedelta(days=N_DATES - 1)

series = m.rows(f"SELECT toString(date) AS date, records FROM aot.attacks WHERE port = {PORT} AND date <= '{end}' ORDER BY date")
by_date = {r["date"]: int(r["records"]) for r in series}
all_vals = np.array([int(r["records"]) for r in series], dtype=float)
all_days = [r["date"] for r in series]

# one forecast per as-of date at the longest horizon; slice per H
def forecast_at(as_of, h):
    idx = [i for i, d in enumerate(all_days) if d < as_of]
    y = np.array([all_vals[i] for i in idx], dtype=float)
    fc = model.forecast(y, prediction_length=h)
    med = np.asarray(fc.median).reshape(-1)[:h]
    lo = np.asarray(fc.quantile(0.1)).reshape(-1)[:h]
    hi = np.asarray(fc.quantile(0.9)).reshape(-1)[:h]
    return med, lo, hi

print(f"port {PORT} ({m.PORTS.get(PORT)}), {N_DATES} as-of dates {start} .. {end}\n")
hdr = f"{'horizon':>8} {'MAE':>12} {'MAPE':>8} {'band':>7} {'dates':>6}"
print(hdr)
print("-" * len(hdr))
for h in HORIZONS:
    maes, apes, covers, n = [], [], [], 0
    d = start
    while d <= end:
        as_of = str(d)
        med, lo, hi = forecast_at(as_of, h)
        act = []
        ok = True
        for i in range(h):
            a = by_date.get(str(date.fromisoformat(as_of) + timedelta(days=i)))
            if a is None:
                ok = False
                break
            act.append(a)
        if not ok or len(act) < h:
            d += timedelta(days=1)
            continue
        errs = [abs(float(med[i]) - act[i]) for i in range(h)]
        ape = [abs(float(med[i]) - act[i]) / act[i] for i in range(h) if act[i]]
        cov = sum(1 for i in range(h) if lo[i] <= act[i] <= hi[i]) / h
        maes.append(np.mean(errs)); apes.append(np.mean(ape) if ape else 0); covers.append(cov); n += 1
        d += timedelta(days=1)
    print(f"{h:>6}d {np.mean(maes):>12,.0f} {np.mean(apes):>8.1%} {np.mean(covers):>7.0%} {n:>6}")

# per-day breakdown for h=3 vs h=7: error by day-offset (day 1..7 after as-of)
print("\nMAE by day-offset (7-day forecast, day 1 = tomorrow):")
per_day = {i: [] for i in range(7)}
d = start
while d <= end:
    as_of = str(d)
    med, lo, hi = forecast_at(as_of, 7)
    act = [by_date.get(str(d + timedelta(days=i))) for i in range(7)]
    if all(a is not None for a in act):
        for i in range(7):
            per_day[i].append(abs(float(med[i]) - act[i]))
    d += timedelta(days=1)
for i in range(7):
    if per_day[i]:
        print(f"  day {i+1}: MAE {np.mean(per_day[i]):>12,.0f}   (n={len(per_day[i])})")