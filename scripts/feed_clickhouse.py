#!/usr/bin/env python3
"""Feeder: pull fresh SANS ISC data and load it into ClickHouse (Cloud or local server).

Two data paths:
  1. porthistory for the 21 watched ports  -> aot.attacks   (daily rows, incremental)
  2. DShield intelfeed (notable IPs)       -> aot.intel     (full refresh, upsert by ip)

The schema is identical to the chdb path in aot_agent_full.py, so the same tables
work on chdb (default) and on ClickHouse Cloud once CLICKHOUSE_HOST is set.

Usage:
  python scripts/feed_clickhouse.py            # incremental: fetch missing days + upsert intel
  python scripts/feed_clickhouse.py --full     # re-fetch from START (2023-01-01)
  python scripts/feed_clickhouse.py --no-intel # attacks only
  python scripts/feed_clickhouse.py --dry-run  # print what would happen, write nothing

Env (.env):
  CLICKHOUSE_HOST   host of your ClickHouse Cloud service (e.g. abcdef.eu-west-1.aws.clickhouse.cloud)
  CLICKHOUSE_PORT   https port (default 8443)
  CLICKHOUSE_USER   usually "owner"
  CLICKHOUSE_PASSWORD
  CLICKHOUSE_SECURE 1 (default)
  CLICKHOUSE_DB     database name (default aot)
Without CLICKHOUSE_HOST the script writes to the local chdb file (AOT_DB) instead.

Cron (daily 06:00 UTC, polite to the ISC API):
  0 6 * * * cd /path/to/ahead-of-time && .venv/bin/python scripts/feed_clickhouse.py >> logs/feed.log 2>&1
"""
from __future__ import annotations

import argparse
import csv
import glob
import io
import json
import os
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

# Load .env if present (values never printed).
env_path = HERE / ".env"
if env_path.exists():
    for line in env_path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, _, v = line.partition("=")
            os.environ.setdefault(k.strip(), v.strip())

UA = os.environ.get("ISC_UA", "ahead-of-time-hackathon/0.1 (contact: luongnv89@users.noreply.github.com)")
PORTS = [21, 23, 25, 53, 80, 110, 111, 135, 137, 139, 143, 443, 445, 1433, 3306, 3389, 5432, 5900, 8080, 27017]
FULL_START = "2023-01-01"
ISC = "https://isc.sans.edu/api"
BATCH = 50_000

DDL = {
    "attacks": """CREATE TABLE IF NOT EXISTS {db}.attacks (
        port UInt16, date Date, records UInt64, targets UInt32, sources UInt32
    ) ENGINE = ReplacingMergeTree ORDER BY (port, date)""",
    "intel": """CREATE TABLE IF NOT EXISTS {db}.intel (
        ip String, label String, fetched DateTime64(3)
    ) ENGINE = ReplacingMergeTree(fetched) ORDER BY ip""",
}


def log(msg: str) -> None:
    print(f"[feed {datetime.now(timezone.utc).strftime('%H:%M:%S')}Z] {msg}", flush=True)


# ---------------- ClickHouse connection ----------------
def get_client():
    """Return (client, kind). kind is 'cloud' (clickhouse-connect) or 'chdb'."""
    host = os.environ.get("CLICKHOUSE_HOST", "").strip()
    if host:
        try:
            import clickhouse_connect  # noqa: PLC0415
        except ImportError:
            sys.exit("clickhouse-connect not installed: pip install clickhouse-connect")
        client = clickhouse_connect.get_client(
            host=host,
            port=int(os.environ.get("CLICKHOUSE_PORT", "8443")),
            username=os.environ.get("CLICKHOUSE_USER", "owner"),
            password=os.environ.get("CLICKHOUSE_PASSWORD", ""),
            secure=os.environ.get("CLICKHOUSE_SECURE", "1") != "0",
        )
        client.command("SELECT 1")  # fail fast on bad credentials
        if not hasattr(client, "query_rows"):
            # clickhouse-connect >= 1.x http client lacks query_rows; adapt to the
            # list-of-dicts contract the chdb shim below provides.
            def _query_rows(sql, _c=client):
                qr = _c.query(sql)
                cols = qr.column_names
                return [dict(zip(cols, row)) for row in qr.result_rows]
            client.query_rows = _query_rows
        if True:
            # clickhouse-connect 1.x requires datetime.date/datetime objects for
            # Date/DateTime columns; wrap insert() to coerce ISO strings.
            _orig_insert = client.insert
            from datetime import date as _D, datetime as _DT

            def _coerce(table, data, column_names=None, _oi=_orig_insert):
                if column_names and data:
                    dcols = [i for i, c in enumerate(column_names)
                             if c in ("date", "as_of")]
                    dtcols = [i for i, c in enumerate(column_names)
                              if c in ("ts", "created_at", "fetched")]
                    if dcols or dtcols:
                        rows = []
                        for row in data:
                            row = list(row)
                            for i in dcols:
                                if isinstance(row[i], str):
                                    row[i] = _D.fromisoformat(row[i][:10])
                            for i in dtcols:
                                v = row[i]
                                if isinstance(v, str):
                                    s = v.replace(" ", "T", 1)
                                    if s.endswith("Z"):
                                        s = s[:-1] + "+00:00"
                                    row[i] = _DT.fromisoformat(s)
                            rows.append(tuple(row))
                        return _oi(table, rows, column_names=column_names)
                return _oi(table, data, column_names=column_names)
            client.insert = _coerce
        return client, "cloud"
    # Local fallback: chdb embedded file (same tables as aot_agent_full.py).
    from chdb import session as chs  # noqa: PLC0415

    path = os.environ.get("AOT_DB", "aot.chdb")
    sess = chs.Session(str(HERE / path))

    class _Chdb:  # minimal shim with the clickhouse_connect API surface we use
        def command(self, sql):
            sess.query(sql)

        def insert(self, table, data, column_names=None):
            buf = io.StringIO()
            w = csv.writer(buf, lineterminator="\n")
            if column_names:
                w.writerow(column_names)
            for row in data:
                w.writerow(row)
            tmp = HERE / f".tmp_feed_{os.getpid()}.csv"
            tmp.write_text(buf.getvalue())
            sess.query(f"INSERT INTO {table} SELECT * FROM file('{tmp}', CSVWithNames)")
            tmp.unlink(missing_ok=True)

        def query_rows(self, sql):
            out = sess.query(sql, "JSONEachRow").bytes().decode()
            return [json.loads(line) for line in out.splitlines() if line.strip()]

    return _Chdb(), "chdb"


def ensure_schema(client, kind, db: str) -> None:
    client.command(f"CREATE DATABASE IF NOT EXISTS {db}")
    for ddl in DDL.values():
        client.command(ddl.format(db=db))
    log(f"schema ready in {db} ({kind})")


# ---------------- ISC fetch helpers ----------------
def isc_json(path: str):
    req = urllib.request.Request(f"{ISC}/{path}", headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)


def porthistory_rows(port: int, start: str, end: str):
    """Yield (date, records, targets, sources) tuples for one port."""
    data = isc_json(f"porthistory/{port}/{start}/{end}?json")
    for k in sorted(data, key=lambda x: (len(x), x)):
        row = data[k]
        if isinstance(row, dict) and row.get("date"):
            yield row["date"], int(row.get("records") or 0), int(row.get("targets") or 0), int(row.get("sources") or 0)


def last_date(client, db: str, port: int) -> date | None:
    rows = client.query_rows(f"SELECT max(date) AS d FROM {db}.attacks WHERE port = {port}")
    d = rows[0]["d"] if rows else None
    return date.fromisoformat(str(d)) if d and str(d) != "0000-00-00" else None


def feed_attacks(client, db: str, kind: str, full: bool) -> int:
    total = 0
    today = date.today().isoformat()
    for p in PORTS:
        last = None if full else last_date(client, db, p)
        if last:
            start = (last + timedelta(days=1)).isoformat()
            if start > today:
                log(f"port {p}: up to date ({last})")
                continue
        else:
            start = FULL_START
        try:
            rows = list(porthistory_rows(p, start, today))
        except Exception as e:
            log(f"port {p}: FETCH FAILED ({e}); continuing")
            time.sleep(30)
            continue
        if not rows:
            log(f"port {p}: no rows for {start}..{today}")
            continue
        for i in range(0, len(rows), BATCH):
            chunk = [(p, d, rec, tgt, src) for d, rec, tgt, src in rows[i:i + BATCH]]
            if kind == "cloud":
                client.insert(f"{db}.attacks", chunk,
                              column_names=["port", "date", "records", "targets", "sources"])
            else:
                client.insert(f"{db}.attacks", chunk)
        total += len(rows)
        log(f"port {p}: +{len(rows)} rows ({start}..{today})")
        time.sleep(2)  # be polite to the ISC API
    log(f"attacks: {total} rows loaded")
    return total


def feed_intel(client, db: str, kind: str) -> int:
    log("fetching DShield intelfeed (XML, ~13 MB)...")
    req = urllib.request.Request(f"{ISC}/intelfeed", headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=180) as r:
        xml_bytes = r.read()
    root = ET.fromstring(xml_bytes)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    rows, n = [], 0
    for ipel in root.iter("ip"):
        if ipel.text:
            rows.append((ipel.text.strip(), (ipel.findtext("description") or "unknown"), now))
            if len(rows) >= BATCH:
                _insertIntel(client, db, kind, rows)
                n += len(rows)
                rows = []
    if rows:
        _insertIntel(client, db, kind, rows)
        n += len(rows)
    log(f"intel: {n} labeled IPs upserted")
    return n


def _insertIntel(client, db, kind, rows):
    if kind == "cloud":
        client.insert(f"{db}.intel", rows, column_names=["ip", "label", "fetched"])
    else:
        client.insert(f"{db}.intel", rows)


# ---------------- main ----------------
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--full", action="store_true", help="re-fetch from 2023-01-01 (default: incremental)")
    ap.add_argument("--no-intel", action="store_true", help="skip the DShield intelfeed")
    ap.add_argument("--no-trigger", action="store_true",
                    help="skip the post-load auto-forecast trigger (default: run it)")
    ap.add_argument("--propose", action="store_true",
                    help="trigger proposals (human queue) instead of forecast-only")
    ap.add_argument("--dry-run", action="store_true", help="fetch nothing, write nothing")
    args = ap.parse_args()
    if args.dry_run:
        log("dry run: nothing to do")
        return

    client, kind = get_client()
    db = os.environ.get("CLICKHOUSE_DB", "aot")
    ensure_schema(client, kind, db)
    log(f"backend: {kind}" + (f" host={os.environ['CLICKHOUSE_HOST']}" if kind == "cloud" else f" path={os.environ.get('AOT_DB', 'aot.chdb')}"))

    n_att = feed_attacks(client, db, kind, full=args.full)
    if not args.no_intel:
        try:
            feed_intel(client, db, kind)
        except Exception as e:
            log(f"intel feed FAILED ({e}); attacks still loaded")
    # Summary
    rows = client.query_rows(f"SELECT count() AS rows, count(DISTINCT port) AS ports, max(date) AS last FROM {db}.attacks")
    r = rows[0]
    log(f"summary: {r['rows']} rows · {r['ports']} ports · latest {r['last']}")

    # Design A trigger: data just changed -> forecast the fresh ports right away.
    if not args.no_trigger and n_att > 0:
        log("triggering auto-forecast for fresh ports...")
        import subprocess  # noqa: PLC0415

        cmd = [sys.executable, str(HERE / "scripts" / "auto_forecast.py"), "once"]
        if args.propose:
            cmd.append("--propose")
        try:
            tr = subprocess.run(cmd, cwd=str(HERE), capture_output=True, text=True, timeout=1800)
            for line in (tr.stdout or "").strip().splitlines():
                log(f"  trigger| {line}")
            if tr.returncode != 0:
                log(f"  trigger exited {tr.returncode}: {(tr.stderr or '').strip()[-300:]}")
        except Exception as e:
            log(f"  trigger FAILED ({e}); data is loaded, forecasts can be run manually")


if __name__ == "__main__":
    main()