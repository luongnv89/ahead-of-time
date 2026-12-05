#!/usr/bin/env python3
"""Freshness watcher: forecast whenever ClickHouse has newer data than the last forecast.

This is design B of the trigger mechanism (see docs): a cheap poll that compares
  max(date) in aot.attacks   vs   max(as_of) in aot.forecasts
and runs the agent's `forecast --all` when the data is ahead. Idempotent by
construction: aot.forecasts is the ledger, so a port is only re-forecast when
its newest data day has no forecast yet.

Two modes:
  watcher  (default)  poll, forecast fresh ports, sleep, repeat
  once                single check (what cron calls)

Usage:
  python scripts/auto_forecast.py once            # one check (cron-friendly)
  python scripts/auto_forecast.py watcher         # loop every --interval seconds
  python scripts/auto_forecast.py once --propose  # also create proposals (human queue)

Env (.env): CLICKHOUSE_* as usual; AOT_FORECAST_INTERVAL (default 300).
Cron example (every 5 minutes):
  */5 * * * * cd /path/to/ahead-of-time && .venv/bin/python scripts/auto_forecast.py once >> logs/auto_forecast.log 2>&1
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

env_path = HERE / ".env"
if env_path.exists():
    for line in env_path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, _, v = line.partition("=")
            os.environ.setdefault(k.strip(), v.strip())

AGENT = str(HERE / "aot_agent_full.py")


def log(msg: str) -> None:
    print(f"[watch {datetime.now(timezone.utc).strftime('%H:%M:%S')}Z] {msg}", flush=True)


def get_client():
    host = os.environ.get("CLICKHOUSE_HOST", "").strip()
    db = os.environ.get("CLICKHOUSE_DB", "aot")
    if host:
        import clickhouse_connect
        client = clickhouse_connect.get_client(
            host=host,
            port=int(os.environ.get("CLICKHOUSE_PORT", "8443")),
            username=os.environ.get("CLICKHOUSE_USER", "owner"),
            password=os.environ.get("CLICKHOUSE_PASSWORD", ""),
            secure=os.environ.get("CLICKHOUSE_SECURE", "1") != "0",
        )
        if not hasattr(client, "query_rows"):
            # clickhouse-connect >= 1.x http client lacks query_rows; adapt to the
            # list-of-dicts contract (same shim as feed_clickhouse.py).
            def _query_rows(sql, _c=client):
                qr = _c.query(sql)
                cols = qr.column_names
                return [dict(zip(cols, row)) for row in qr.result_rows]
            client.query_rows = _query_rows
        return client, db

    from chdb import session as chs
    sess = chs.Session(str(HERE / os.environ.get("AOT_DB", "aot.chdb")))

    class _Chdb:
        def query_rows(self, sql):
            import json
            out = sess.query(sql, "JSONEachRow").bytes().decode()
            return [json.loads(x) for x in out.splitlines() if x.strip()]

    return _Chdb(), db


def fresh_ports(client, db: str) -> list[int]:
    """Ports whose newest attack day is newer than their newest forecast as_of.

    Both tables are compared per port, so the watcher is idempotent: a port only
    shows up when it actually has data we have not forecast yet.
    """
    sql = f"""
        SELECT a.port AS port, toString(a.md) AS data_max, toString(f.md) AS fc_max
        FROM (SELECT port, max(date) AS md FROM {db}.attacks GROUP BY port) AS a
        LEFT JOIN (SELECT port, max(as_of) AS md FROM {db}.forecasts GROUP BY port) AS f
          ON a.port = f.port
        ORDER BY a.port
        """
    out = []
    for r in client.query_rows(sql):
        dmax = str(r["data_max"])[:10]
        fmax = str(r["fc_max"])[:10] if r["fc_max"] and str(r["fc_max"]) != "None" else "0000-00-00"
        # data is "fresh" when its newest day is after the newest forecast as_of
        if dmax > fmax:
            out.append(int(r["port"]))
    return out


def run_forecast(ports: list[int], propose: bool, as_of: str | None) -> bool:
    """Invoke the agent. --all would re-forecast everything; we pass explicit ports
    via repeated --port by calling once per port (the CLI takes a single port)."""
    cmd_base = [sys.executable, AGENT, "propose" if propose else "forecast"]
    if as_of:
        cmd_base += ["--as-of", as_of]
    ok = 0
    for p in ports:
        r = subprocess.run(cmd_base + ["--port", str(p)], cwd=str(HERE),
                           capture_output=True, text=True, timeout=600)
        tail = (r.stdout or r.stderr).strip().splitlines()
        log(f"port {p}: {'ok' if r.returncode == 0 else 'FAIL'}" + (f" — {tail[-1]}" if tail else ""))
        ok += r.returncode == 0
    log(f"forecast run: {ok}/{len(ports)} ports ok")
    return ok > 0


def check_once(propose: bool, as_of: str | None) -> None:
    client, db = get_client()
    ports = fresh_ports(client, db)
    if not ports:
        log("no fresh data — nothing to do")
        return
    log(f"fresh data on ports {ports} — running forecast")
    run_forecast(ports, propose, as_of)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("mode", choices=["once", "watcher"], nargs="?", default="once")
    ap.add_argument("--propose", action="store_true",
                    help="also create proposals (human approval queue); default: forecast only")
    ap.add_argument("--as-of", help="override as-of date (default: today)")
    ap.add_argument("--interval", type=int,
                    default=int(os.environ.get("AOT_FORECAST_INTERVAL", "300")),
                    help="watcher sleep seconds (default 300)")
    args = ap.parse_args()

    if args.mode == "once":
        check_once(args.propose, args.as_of)
        return
    log(f"watcher started (interval {args.interval}s, propose={args.propose})")
    while True:
        try:
            check_once(args.propose, args.as_of)
        except Exception as e:
            log(f"check failed: {e}")
        time.sleep(args.interval)


if __name__ == "__main__":
    main()