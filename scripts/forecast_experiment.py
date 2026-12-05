"""Forecast experiment: Timestral history window and model size vs 7-day forecast quality.

Rolling-origin backtest: for each as-of date (every 4 days, 2026-06-02 .. 2026-11-27) Timestral sees
only data before the as-of date and forecasts the next 7 days, scored against the real ISC counts.
Every forecast is logged in aot.forecasts (model + timestamp). Results: docs/model-comparison.md.

Usage (from the repo root, after `python aot_agent_full.py load`):
  PYTHONPATH=. WINDOWS=0 TIMESTRAL_MODEL=mistralai/Timestral-5M python scripts/forecast_experiment.py 23 out.csv
  PYTHONPATH=. WINDOWS=1,3,5,7,0 python scripts/forecast_experiment.py 23 out.csv   # 0 = all history
"""
import csv, sys, time
from datetime import date, timedelta
import numpy as np
import aot_agent_full as A
import json, os, uuid
from datetime import datetime, timezone

def short_forecast(port, as_of, hd):
    """Same as A.forecast but without the 7-day minimum-history guard (experiment only).
    Still logs every forecast to aot.forecasts with model + timestamp (ground rule 4)."""
    from timestral import TimestralForecaster
    q = f"SELECT date, records FROM aot.attacks WHERE port = {port} AND date < '{as_of}' AND date < today()"
    if hd:
        q += f" AND date >= '{date.fromisoformat(as_of) - timedelta(days=hd)}'"
    y = np.array([float(r["records"]) for r in A.rows(q + " ORDER BY date")])
    name = os.environ.get("TIMESTRAL_MODEL", "mistralai/Timestral-123M")
    if A._MODEL is None:
        A._MODEL = TimestralForecaster.from_pretrained(name)
    fc = A._MODEL.forecast(y, prediction_length=H)
    med, lo, hi = (np.asarray(x).reshape(-1)[:H] for x in (fc.median, fc.quantile(0.1), fc.quantile(0.9)))
    s = date.fromisoformat(as_of)
    days = [{"date": str(s + timedelta(days=i)), "median": int(m), "p10": int(a), "p90": int(b)}
            for i, (m, a, b) in enumerate(zip(med, lo, hi))]
    avg, peak = float(np.mean(y[-H:])), max(d["p90"] for d in days)
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    A.db().query(f"""INSERT INTO aot.forecasts VALUES ('{uuid.uuid4().hex[:8]}', {port}, '{as_of}', '{ts}',
        '{A.esc(name)}', {H}, {int(avg)}, {int(peak)}, {round(peak / avg, 2) if avg else 0.0}, '{A.esc(json.dumps(days))}')""")
    return {"forecast_next_7": days}

port, out = int(sys.argv[1]), sys.argv[2]
WINDOWS = [int(x) for x in os.environ.get("WINDOWS", "1,3,5,7,0").split(",")]  # 0 = all history
H = A.H
asofs, d = [], date(2026, 6, 2)
while d <= date(2026, 11, 27):
    asofs.append(str(d)); d += timedelta(days=4)

allrows = {str(r["date"]): float(r["records"]) for r in A.rows(
    f"SELECT date, records FROM aot.attacks WHERE port = {port} ORDER BY date")}

def ql(q, f, a):          # pinball loss
    return np.maximum(q * (a - f), (q - 1) * (a - f))

def metrics(name, hd, as_of, med, lo, hi, act, base, naive_mae):
    err = med - act
    wql = (ql(0.1, lo, act).sum() + ql(0.5, med, act).sum() + ql(0.9, hi, act).sum()) * 2 / 3 / act.sum()
    elev_act = act.max() > 1.5 * base
    elev_pred = hi.max() > 1.5 * base
    return {"port": port, "model": name, "history": hd, "as_of": as_of,
            "mae": np.abs(err).mean(), "mape": (np.abs(err) / act).mean(),
            "bias": err.mean() / act.mean(), "coverage": ((lo <= act) & (act <= hi)).mean(),
            "width": (hi - lo).mean() / act.mean(), "wql": wql,
            "mase": np.abs(err).mean() / naive_mae if naive_mae else np.nan,
            "peak_act": act.max(), "peak_p90": hi.max(), "base": base,
            "elev_act": int(elev_act), "elev_pred": int(elev_pred)}

res, t0 = [], time.time()
for as_of in asofs:
    s = date.fromisoformat(as_of)
    act = np.array([allrows[str(s + timedelta(days=i))] for i in range(H)])
    past = np.array([allrows[str(s - timedelta(days=i))] for i in range(H, 0, -1)])   # last 7 days
    base = past.mean()
    naive_mae = np.abs(past - act).mean()            # seasonal naive = repeat last week
    res.append(metrics("seasonal_naive", -1, as_of, past, past, past, act, base, naive_mae))
    flat = np.full(H, base)
    res.append(metrics("flat_mean7", -1, as_of, flat, flat, flat, act, base, naive_mae))
    for hd in WINDOWS:
        fc = short_forecast(port, as_of, hd)
        days = fc["forecast_next_7"]
        med = np.array([x["median"] for x in days], float)
        lo = np.array([x["p10"] for x in days], float)
        hi = np.array([x["p90"] for x in days], float)
        res.append(metrics("timestral", hd, as_of, med, lo, hi, act, base, naive_mae))
    print(f"port {port} {as_of} done ({time.time() - t0:.0f}s)", flush=True)

with open(out, "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(res[0].keys()))
    w.writeheader(); w.writerows(res)
print("wrote", out)
