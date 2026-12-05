#!/usr/bin/env python
"""One-shot migration: local aot.chdb -> ClickHouse Cloud. Throwaway."""
import os, sys, re, json
import clickhouse_connect
from chdb import session as chs

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(HERE, "aot.chdb")

# --- load .env without printing secrets ---
def load_env(path):
    env = {}
    for line in open(path):
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip()
    return env

env = load_env(os.path.join(HERE, ".env"))
host = re.sub(r"^https?://", "", env["CLICKHOUSE_HOST"]).split(":")[0]
port = int(env.get("CLICKHOUSE_PORT") or 8443)
user = env["CLICKHOUSE_USER"]
pw = env["CLICKHOUSE_PASSWORD"]
cloud_db = env.get("CLICKHOUSE_DB", "aot")

DDL = {
    "attacks": """CREATE TABLE IF NOT EXISTS {db}.attacks (port UInt16, date Date, records UInt64,
               targets UInt32, sources UInt32) ENGINE = ReplacingMergeTree ORDER BY (port, date)""",
    "events": """CREATE TABLE IF NOT EXISTS {db}.events (id String, ts DateTime64(3), event String,
               actor String, payload String) ENGINE = MergeTree ORDER BY (id, ts)""",
    "forecasts": """CREATE TABLE IF NOT EXISTS {db}.forecasts (id String, port UInt16, as_of Date,
               created_at DateTime64(3), model String, horizon UInt8, last_7_average UInt64,
               p90_peak UInt64, p90_peak_ratio Float64, days String)
               ENGINE = MergeTree ORDER BY (port, as_of, created_at)""",
    "ipinfo": """CREATE TABLE IF NOT EXISTS {db}.ipinfo (ip String, asn UInt32, asname String,
               country String, network String, abuse_contact String, fetched DateTime64(3))
               ENGINE = ReplacingMergeTree(fetched) ORDER BY ip""",
    "intel": """CREATE TABLE IF NOT EXISTS {db}.intel (ip String, label String,
               fetched DateTime64(3)) ENGINE = ReplacingMergeTree(fetched) ORDER BY ip""",
}
COLS = {
    "attacks": ["port", "date", "records", "targets", "sources"],
    "events": ["id", "ts", "event", "actor", "payload"],
    "forecasts": ["id", "port", "as_of", "created_at", "model", "horizon",
                  "last_7_average", "p90_peak", "p90_peak_ratio", "days"],
    "ipinfo": ["ip", "asn", "asname", "country", "network", "abuse_contact", "fetched"],
    "intel": ["ip", "label", "fetched"],
}

print(f"Connecting to ClickHouse Cloud at {host}:{port} db={cloud_db} ...")
client = clickhouse_connect.get_client(host=host, port=port, username=user,
                                       password=pw, secure=True, database="default")
client.command("CREATE DATABASE IF NOT EXISTS aot")
for t, ddl in DDL.items():
    client.command(ddl.format(db="aot"))
print("DDL executed for: " + ", ".join(DDL))

ls = chs.Session(DB)
total_migrated = 0
results = {}
for t in ["attacks", "intel", "forecasts", "events", "ipinfo"]:
    cols = COLS[t]
    r = ls.query(f"SELECT {', '.join(cols)} FROM aot.{t}", "JSONEachRow")
    raw = r.data()
    raw = raw.decode() if isinstance(raw, bytes) else raw
    data = [json.loads(l) for l in raw.splitlines() if l.strip()]
    src_n = len(data)
    # convert to list-of-lists preserving column order
    from datetime import datetime, date as _date
    DATE_COLS = {"attacks": {"date"}, "forecasts": {"as_of"}}
    DT_COLS = {"events": {"ts"}, "forecasts": {"created_at"}, "ipinfo": {"fetched"}, "intel": {"fetched"}}
    def conv(row):
        out = []
        for c in cols:
            v = row.get(c)
            if c in ("port", "records", "targets", "sources", "asn", "horizon", "last_7_average", "p90_peak"):
                out.append(int(v))
            elif c == "p90_peak_ratio":
                out.append(float(v))
            elif c in DATE_COLS.get(t, ()) and v:
                out.append(_date.fromisoformat(str(v)[:10]))
            elif c in DT_COLS.get(t, ()) and v:
                s = str(v).replace(" ", "T", 1)
                if s.endswith("Z"):
                    s = s[:-1] + "+00:00"
                out.append(datetime.fromisoformat(s))
            else:
                out.append("" if v is None else str(v))
        return out
    payload = [conv(r) for r in data]
    B = 10000
    for i in range(0, len(payload), B):
        client.insert(f"aot.{t}", payload[i:i+B], column_names=cols)
    dst_n = client.command(f"SELECT count() FROM aot.{t}")
    results[t] = (src_n, dst_n)
    total_migrated += src_n
    print(f"{t}: source={src_n} target={dst_n}")

print("TOTAL rows migrated:", total_migrated)
print("RESULTS:", results)
