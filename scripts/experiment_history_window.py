"""Compare forecast quality: last-7-days window vs full history.

Mirrors the agent's forecast() (Timestral, same quantiles) but parameterized by
history window, then scores every as-of date against the actual H days that
followed. Run: .venv/bin/python scripts/experiment_history_window.py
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

H = 7
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 23
WINDOWS = [7, 14, 30, 60, 90, 180, 365, 0]  # 0 = full history
N_DATES = 30

model = TimestralForecaster.from_pretrained(os.environ.get("TIMESTRAL_MODEL", "mistralai/Timestral-123M"))

# last as-of with H full actual days available
last = m.rows(f"SELECT toString(max(date)) AS d FROM aot.attacks WHERE port = {PORT} AND date < today()")[0]["d"]
end = date.fromisoformat(last) - timedelta(days=H - 1)
start = end - timedelta(days=N_DATES - 1)

# cache the series once
series = m.rows(f"SELECT toString(date) AS date, records FROM aot.attacks WHERE port = {PORT} AND date <= '{end}' ORDER BY date")
by_date = {r["date"]: int(r["records"]) for r in series}
all_days = [r["date"] for r in series]
all_vals = np.array([int(r["records"]) for r in series], dtype=float)

def window_series(as_of, win):
    """Values Timestral would see: data < as_of, limited to last `win` days (0=all)."""
    idx = [i for i, d in enumerate(all_days) if d < as_of]
    if win:
        idx = idx[-win:]
    return np.array([all_vals[i] for i in idx], dtype=float)

def actuals(as_of):
    out = []
    d = date.fromisoformat(as_of)
    for i in range(H):
        out.append(by_date.get(str(d + timedelta(days=i)), None))
    return out

print(f"port {PORT} ({m.PORTS.get(PORT)}), {N_DATES} as-of dates {start} .. {end}, horizon {H}d\n")
hdr = f"{'window':>8} {'MAE':>12} {'MAPE':>8} {'band':>7} {'n':>4}"
print(hdr)
print("-" * len(hdr))
results = {}
for win in WINDOWS:
    maes, apes, covers, n = [], [], [], 0
    d = start
    while d <= end:
        as_of = str(d)
        y = window_series(as_of, win)
        act = actuals(as_of)
        if len(y) < max(H, 3) or any(a is None for a in act):
            d += timedelta(days=1)
            continue
        fc = model.forecast(y, prediction_length=H)
        med = np.asarray(fc.median).reshape(-1)[:H]
        lo = np.asarray(fc.quantile(0.1)).reshape(-1)[:H]
        hi = np.asarray(fc.quantile(0.9)).reshape(-1)[:H]
        errs = [abs(float(med[i]) - act[i]) for i in range(H)]
        ape = [abs(float(med[i]) - act[i]) / act[i] for i in range(H) if act[i]]
        cov = sum(1 for i in range(H) if lo[i] <= act[i] <= hi[i]) / H
        maes.append(np.mean(errs)); apes.append(np.mean(ape) if ape else 0); covers.append(cov); n += 1
        d += timedelta(days=1)
    label = "full" if win == 0 else f"{win}d"
    print(f"{label:>8} {np.mean(maes):>12,.0f} {np.mean(apes):>8.1%} {np.mean(covers):>7.0%} {n:>4}")
    results[label] = (np.mean(maes), np.mean(apes), np.mean(covers))

# also: what does a naive "repeat last value" baseline score? (sanity)
maes = []
d = start
while d <= end:
    as_of = str(d)
    y = window_series(as_of, 0)
    act = actuals(as_of)
    if len(y) < H or any(a is None for a in act):
        d += timedelta(days=1); continue
    last_v = y[-1]
    maes.append(np.mean([abs(last_v - a) for a in act]))
    d += timedelta(days=1)
print(f"{'naive':>8} {np.mean(maes):>12,.0f} {'(repeat last day)':>8}")