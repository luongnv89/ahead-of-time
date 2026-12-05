"""Ahead of the Attack: multi-agent forecast-then-prescribe system for network attack waves.

ClickHouse (chDB) -> ORCHESTRATOR (Mistral Large 4 plans the run) -> three agents:
  FORECASTER  Timestral zero-shot forecast from ClickHouse SQL (every forecast logged, ground rule 1)
  CONTEXT     MITRE ATT&CK (via mitre-mcp) + geo/ASN of top source IPs (ISC API, cached) + SQL intensity
  DECIDER     prescription with uncertainty; STOPS AND ASKS a human when the signal is ambiguous
-> deterministic guardrail (re-verifies every ATT&CK ID) -> pending proposal -> human approves -> dry run.
Every run is one Langfuse trace with a span per agent. Replay any past date with --as-of; score it
against what really happened (`score`, `eval`); mirror the jury's hidden holdout with `eval --holdout`.

Setup
  pip install torch git+https://github.com/mistralai/timestral.git pandas chdb mistralai anthropic langfuse mcp mitre-mcp
  mitre-mcp --http --port 8000          # in another terminal (first run downloads ATT&CK data)
  python aot_agent_full.py intel        # once: cache DShield intel labels + top-source geo/ASN

Commands
  python aot_agent_full.py load                                  # datasets/*.csv -> ClickHouse
  python aot_agent_full.py intel [--no-geo]                      # pull ISC context caches
  python aot_agent_full.py propose --port 23 [--as-of 2026-09-08] [--offline] [--llm mistral|anthropic]
  python aot_agent_full.py approve <id> --by Luong               # interactive: you retype the id
  python aot_agent_full.py reject  <id> --by Luong
  python aot_agent_full.py answer  <id> --by Luong --text "..."  # reply to an ask_human proposal
  python aot_agent_full.py execute <id>                          # only if approved; dry run only
  python aot_agent_full.py score   <id>                          # needs 7 days of actuals after as-of
  python aot_agent_full.py eval --port 23 --from A --to B --every 7 [--repeat 1] [--offline] [--llm ...]
  python aot_agent_full.py eval --port 23 --holdout [--days 30]  # jury-style unseen-window backtest
  python aot_agent_full.py log

Env (read from a .env file next to this script or in the current directory; shell vars win)
  LLM_PROVIDER (mistral|anthropic; default: whichever key is set, Mistral first; --llm overrides)
  MISTRAL_API_KEY, MISTRAL_MODEL (default mistral-large-4)
  ANTHROPIC_API_KEY, ANTHROPIC_MODEL (default claude-opus-5-5), ANTHROPIC_EFFORT (default high)
  LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY, LANGFUSE_HOST or LANGFUSE_BASE_URL (https://cloud.langfuse.com for EU)
  MITRE_MCP_URL (default http://localhost:8000/mcp)
  TIMESTRAL_MODEL (default mistralai/Timestral-123M)
  --offline: no LLM calls (fixed rules decide), but mitre-mcp, Timestral, ClickHouse and Langfuse
             are all real. Context uses cached geo/intel only (no new ISC calls).

Data: SANS Internet Storm Center (DShield), CC BY-NC-SA 4.0.
"""
import argparse
import asyncio
import contextlib
import glob
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import date, datetime, timedelta, timezone

import numpy as np
from chdb import session as chs


def load_env(*paths):
    """Read KEY=VALUE lines from .env files into os.environ. Variables already set in the
    shell win. Stdlib only, so no extra dependency."""
    for path in paths:
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, val = line.removeprefix("export ").split("=", 1)
                key, val = key.strip(), val.strip()
                if len(val) >= 2 and val[0] == val[-1] and val[0] in "'\"":
                    val = val[1:-1]
                else:
                    val = val.split(" #", 1)[0].rstrip()
                os.environ.setdefault(key, val)
    # Newer Langfuse docs call it LANGFUSE_BASE_URL; older SDKs read LANGFUSE_HOST. Accept both.
    if os.environ.get("LANGFUSE_BASE_URL") and not os.environ.get("LANGFUSE_HOST"):
        os.environ["LANGFUSE_HOST"] = os.environ["LANGFUSE_BASE_URL"]


load_env(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"), os.path.join(os.getcwd(), ".env"))

DB = os.environ.get("AOT_DB", "aot.chdb")
MCP_URL = os.environ.get("MITRE_MCP_URL", "http://localhost:8000/mcp")
ISC_API = "https://isc.sans.edu/api"
ISC_UA = "ahead-of-time-hackathon/0.1 (contact: luongnv89@users.noreply.github.com)"
HERE = os.path.dirname(os.path.abspath(__file__))

# 20 services (ground rule: many series, SQL does the aggregation). Port -> service name.
PORTS = {21: "FTP", 22: "SSH", 23: "Telnet", 25: "SMTP", 53: "DNS", 80: "HTTP", 110: "POP3",
         111: "rpcbind", 135: "MSRPC", 137: "NetBIOS-NS", 139: "NetBIOS-SSN", 143: "IMAP",
         443: "HTTPS", 445: "SMB", 1433: "MSSQL", 3306: "MySQL", 3389: "RDP", 5432: "PostgreSQL",
         5900: "VNC", 8080: "HTTP-alt", 27017: "MongoDB"}
# Horizon and history window are configurable (dashboard Settings page sends these env vars).
H = max(1, int(os.environ.get("AOT_HORIZON", "7")))
HISTORY_DAYS = int(os.environ.get("AOT_HISTORY_DAYS", "0"))   # 0 = all available history
# ask_human is the decider's "stop and ask" move: it is NOT an escalation and NOT a final action.
ACTIONS = ["no_change", "raise_alert_level", "rate_limit_service", "geo_or_asn_block_review", "investigate", "ask_human"]
ESCALATING = set(ACTIONS) - {"no_change", "ask_human"}
ELEVATED = 1.25   # a week is "elevated" if its peak is 25% above the previous week's average
TOOL_OUTPUT_MAX = 3000

# Tools the agent may call on mitre-mcp. Small schemas on purpose: fewer tokens, fewer bad calls.
AGENT_TOOLS = {
    "get_technique_by_id": {
        "description": "Look up one MITRE ATT&CK technique by ID (e.g. T1110 or T1595.001). Use it to check every ID you cite.",
        "parameters": {"type": "object", "properties": {"technique_id": {"type": "string"}}, "required": ["technique_id"]},
    },
    "get_techniques_by_tactic": {
        "description": "List ATT&CK techniques for a tactic shortname, e.g. reconnaissance, credential-access, impact, lateral-movement.",
        "parameters": {"type": "object", "properties": {"tactic_shortname": {"type": "string"}, "limit": {"type": "integer"}}, "required": ["tactic_shortname"]},
    },
    "get_techniques_mitigated_by_mitigation": {
        "description": "List techniques addressed by a named ATT&CK mitigation, e.g. 'Network Intrusion Prevention'.",
        "parameters": {"type": "object", "properties": {"mitigation_name": {"type": "string"}, "limit": {"type": "integer"}}, "required": ["mitigation_name"]},
    },
}

SYSTEM = f"""You are the DECIDER agent of a forecast-then-prescribe SOC team. The FORECASTER has
produced a {H}-day forecast (median, p10, p90 per day; p90 is the 'plan for a bad day' level) and the
CONTEXT agent has assembled: per-source attack intensity (7d vs 30d, computed in SQL), the top
source IPs with their ASN/country, and notable-IP labels. Input is JSON with keys 'forecast' and
'context'.
Task:
1. Decide ONE action from {ACTIONS}.
   Escalate (any action other than no_change or ask_human) only if the forecast p90 peak or the most
   recent actual day is more than {ELEVATED}x last_7_average (the input gives
   p90_peak_vs_last_7_average and latest_actual_vs_last_7_average). Otherwise answer no_change: most
   weeks are normal, and a false alarm costs analyst time. The forecast band covers the NEXT {H} days,
   so do not compare the past actuals against it.
2. STOP AND ASK when the signal is genuinely ambiguous: the ratio sits near the threshold, the
   intensity signal and the level signal disagree, or the geo/ASN evidence is too thin to justify a
   block review. Then answer action 'ask_human' with a specific 'question' for the operator. Asking
   is a valid, valued outcome; a confident wrong escalation is not.
3. If you escalate to geo_or_asn_block_review, you MUST cite the geo/ASN evidence from the context
   (which countries/ASNs the top sources come from, and the intensity signal). Never recommend a
   block review without that evidence.
4. Use the mitre-mcp tools to identify 1-3 ATT&CK techniques that match this activity on this
   service, and check each ID with get_technique_by_id. Never cite an ID you did not check.
5. Answer with JSON only, no prose:
   {{"action": str, "reason": str (one sentence citing at least one forecast or actual number),
     "techniques": [ATT&CK IDs], "mitigations": [ATT&CK mitigation names, optional],
     "question": str (ONLY when action is ask_human),
     "confidence": "low"|"medium"|"high"}}
You cannot execute anything: a human approves or rejects your proposal."""

ORCH_SYSTEM = """You are the ORCHESTRATOR of a forecast-then-prescribe SOC agent team. Given one
service and date, produce a short execution plan as JSON: which agent takes which step. Your agents:
  forecaster - runs the Timestral zero-shot forecast over ClickHouse SQL for the service
  context    - assembles MITRE ATT&CK techniques and geo/ASN/intensity evidence for the service
  decider    - writes the prescription with uncertainty, or stops and asks the operator
Answer with JSON only: {"plan": [{"agent": str, "step": str}], "rationale": str}"""

# Offline stand-in for the LLM decision (the ATT&CK lookups still go through mitre-mcp).
OFFLINE_TECHNIQUES = {22: ["T1110", "T1021.004"], 23: ["T1595.001", "T1110"], 445: ["T1021.002", "T1210"], 3389: ["T1021.001", "T1110"]}
OFFLINE_TECHNIQUES_DEFAULT = ["T1595.001", "T1110"]   # scanning / brute-force fallback for the other ports


# ---------------- ClickHouse ----------------
# Data layer: ClickHouse Cloud when CLICKHOUSE_HOST is set, else local chdb (offline dev).
# Every read/write in this file goes through db()/rows(), so switching backends is one place.
_cloud_client = None


def _cloud():
    """Lazy ClickHouse Cloud client, or None when Cloud is not configured."""
    global _cloud_client
    if _cloud_client is None:
        host = os.environ.get("CLICKHOUSE_HOST", "").strip()
        if not host:
            return None
        import clickhouse_connect
        _cloud_client = clickhouse_connect.get_client(
            host=host.replace("https://", "").replace("http://", "").split(":")[0],
            port=int(os.environ.get("CLICKHOUSE_PORT", "8443")),
            username=os.environ.get("CLICKHOUSE_USER", "default"),
            password=os.environ.get("CLICKHOUSE_PASSWORD", ""),
            secure=os.environ.get("CLICKHOUSE_SECURE", "1") != "0",
            database=os.environ.get("CLICKHOUSE_DB", "aot"),
        )
    return _cloud_client


class _BytesResult:
    """Minimal chdb-result stand-in: .bytes() only."""

    def __init__(self, data):
        self._data = data

    def bytes(self):
        return self._data


class _CloudSession:
    """chdb-compatible shim over clickhouse-connect: query(sql, fmt) -> object with .bytes()."""

    def query(self, sql, fmt="JSONEachRow"):
        c = _cloud()
        stripped = sql.strip()
        if stripped.upper().startswith(("INSERT", "CREATE", "OPTIMIZE", "ALTER")):
            c.command(stripped)
            return _BytesResult(b"")
        qr = c.query(stripped)
        cols = qr.column_names
        recs = []
        import datetime as _dt
        for row in qr.result_rows:
            rec = {}
            for k, v in zip(cols, row):
                rec[k] = v.isoformat() if isinstance(v, (_dt.datetime, _dt.date)) else v
            recs.append(rec)
        if fmt == "PrettyCompactMonoBlock":
            # Simple table rendering for the `log` command.
            if not recs:
                return _BytesResult(b"(empty)")
            widths = {k: max(len(k), *(len(str(r.get(k, ""))) for r in recs)) for k in cols}
            head = "  ".join(k.ljust(widths[k]) for k in cols)
            body = "\n".join("  ".join(str(r.get(k, "")).ljust(widths[k]) for k in cols) for r in recs)
            return _BytesResult((head + "\n" + body).encode())
        return _BytesResult(("\n".join(json.dumps(r) for r in recs)).encode())


def db():
    if _cloud():
        return _CloudSession()
    return chs.Session(DB)


def rows(sql):
    out = db().query(sql, "JSONEachRow").bytes().decode()
    return [json.loads(line) for line in out.splitlines() if line.strip()]


def esc(s):
    return str(s).replace("\\", "\\\\").replace("'", "\\'")


def log_event(pid, event, actor, payload):
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    db().query(f"INSERT INTO aot.events VALUES ('{esc(pid)}', '{ts}', '{esc(event)}', '{esc(actor)}', '{esc(json.dumps(payload))}')")


def status(pid):
    r = rows(f"SELECT event FROM aot.events WHERE id = '{esc(pid)}' AND event != 'scored' ORDER BY ts DESC LIMIT 1")
    return r[0]["event"] if r else None


def proposal_payload(pid):
    r = rows(f"SELECT payload FROM aot.events WHERE id = '{esc(pid)}' AND event IN ('pending', 'invalid', 'eval') ORDER BY ts LIMIT 1")
    if not r:
        sys.exit(f"no proposal {pid}")
    return json.loads(r[0]["payload"])


def cmd_load(_):
    s = db()
    s.query("CREATE DATABASE IF NOT EXISTS aot")
    s.query("""CREATE TABLE IF NOT EXISTS aot.attacks (port UInt16, date Date, records UInt64,
               targets UInt32, sources UInt32) ENGINE = ReplacingMergeTree ORDER BY (port, date)""")
    s.query("""CREATE TABLE IF NOT EXISTS aot.events (id String, ts DateTime64(3), event String,
               actor String, payload String) ENGINE = MergeTree ORDER BY (id, ts)""")
    # Ground rule 1: every forecast is stored with WHEN it was made and WHICH model produced it.
    s.query("""CREATE TABLE IF NOT EXISTS aot.forecasts (id String, port UInt16, as_of Date,
               created_at DateTime64(3), model String, horizon UInt8, last_7_average UInt64,
               p90_peak UInt64, p90_peak_ratio Float64, days String)
               ENGINE = MergeTree ORDER BY (port, as_of, created_at)""")
    # Context caches (Tier 1): per-IP geo/ASN and DShield notable-IP labels.
    s.query("""CREATE TABLE IF NOT EXISTS aot.ipinfo (ip String, asn UInt32, asname String,
               country String, network String, abuse_contact String, fetched DateTime64(3))
               ENGINE = ReplacingMergeTree(fetched) ORDER BY ip""")
    s.query("""CREATE TABLE IF NOT EXISTS aot.intel (ip String, label String,
               fetched DateTime64(3)) ENGINE = ReplacingMergeTree(fetched) ORDER BY ip""")
    files = sorted(glob.glob(os.path.join(HERE, "datasets", "isc_port_*.csv")))
    if not files:
        sys.exit("no datasets/isc_port_*.csv found; run scripts/fetch_isc.sh first")
    for path in files:
        p = int(re.search(r"isc_port_(\d+)\.csv", path).group(1))
        s.query(f"""INSERT INTO aot.attacks SELECT {p}, toDate(date), records, targets, sources
                    FROM file('{path}', CSVWithNames)""")
    s.query("OPTIMIZE TABLE aot.attacks FINAL")
    print(s.query("SELECT port, count() AS days, min(date) AS first, max(date) AS last FROM aot.attacks GROUP BY port ORDER BY port", "PrettyCompactMonoBlock").bytes().decode())


# ---------------- Timestral (FORECASTER agent's engine) ----------------
_MODEL = None


def forecast(port, as_of):
    """Forecast the H days starting at as_of, using only data before as_of (and before today:
    the newest day can be incomplete). Every forecast is logged to aot.forecasts.
    AOT_HISTORY_DAYS (optional) limits how much past data Timestral sees."""
    global _MODEL
    from timestral import TimestralForecaster
    cutoff = ""
    if HISTORY_DAYS:
        cutoff = str(date.fromisoformat(as_of) - timedelta(days=HISTORY_DAYS))
    data = rows(f"SELECT date, records FROM aot.attacks WHERE port = {port} AND date < '{as_of}' AND date < today()"
                + (f" AND date >= '{cutoff}'" if cutoff else "") + " ORDER BY date")
    min_hist = max(H, min(60, HISTORY_DAYS)) if HISTORY_DAYS else 60
    if len(data) < min_hist:
        sys.exit(f"not enough history before {as_of} (need {min_hist} days, got {len(data)})")
    y = np.array([float(r["records"]) for r in data])
    name = os.environ.get("TIMESTRAL_MODEL", "mistralai/Timestral-123M")
    if _MODEL is None:
        _MODEL = TimestralForecaster.from_pretrained(name)
    fc = _MODEL.forecast(y, prediction_length=H)
    med, lo, hi = (np.asarray(x).reshape(-1)[:H] for x in (fc.median, fc.quantile(0.1), fc.quantile(0.9)))
    start = date.fromisoformat(as_of)
    base_win = y[-H:]                      # baseline window = last H days (H configurable)
    avg = float(np.mean(base_win))
    days = [{"date": str(start + timedelta(days=i)), "median": int(m), "p10": int(a), "p90": int(b)}
            for i, (m, a, b) in enumerate(zip(med, lo, hi))]
    peak = max(d["p90"] for d in days)
    result = {
        "service": f"{PORTS.get(port, 'port ' + str(port))} (port {port})", "model": name, "as_of": as_of,
        "last_7_actual": [{"date": r["date"], "reports": int(r["records"])} for r in data[-H:]],
        "last_7_average": int(avg),
        "p90_peak_vs_last_7_average": round(float(peak) / avg, 2) if avg else 0.0,
        "latest_actual_vs_last_7_average": round(y[-1] / avg, 2) if avg else 0.0,
        "forecast_next_7": days,
    }
    # Ground rule 1: log WHEN + WHICH MODEL, so every forecast is auditable in SQL.
    fid = uuid.uuid4().hex[:8]
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    db().query(f"""INSERT INTO aot.forecasts VALUES ('{fid}', {port}, '{as_of}', '{ts}', '{esc(name)}',
        {H}, {int(avg)}, {int(peak)}, {round(float(peak) / avg, 2) if avg else 0.0}, '{esc(json.dumps(days))}')""")
    return result


# ---------------- tracing ----------------
class _NoObs:
    def update(self, **kw):
        return self


@contextlib.contextmanager
def _noop(**kw):
    yield _NoObs()


def tracer():
    if os.environ.get("LANGFUSE_PUBLIC_KEY") and os.environ.get("LANGFUSE_SECRET_KEY"):
        from langfuse import get_client
        return get_client()
    print("! Langfuse keys not set: running UNTRACED (the hackathon rules require tracing)", file=sys.stderr)
    return None


def obs(lf, **kw):
    return lf.start_as_current_observation(**kw) if lf else _noop(**kw)


# ---------------- ISC API (CONTEXT agent's data) ----------------
def isc_get(path, timeout=40, retries=3):
    """GET an ISC API path with a polite User-Agent; returns parsed JSON. Backs off on 429."""
    url = f"{ISC_API}/{path}"
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": ISC_UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            last = e
            if e.code == 429 and attempt < retries - 1:
                time.sleep(int(e.headers.get("Retry-After", 60) or 60))
                continue
            raise
    raise last


def sql_intensity(port, as_of):
    """SQL does the aggregation: per-source attack intensity and breadth, 7d window vs 30d.
    Rising per-source intensity with stable sources = a few scanners working harder (targeted);
    rising source count = a wave (new bots recruited)."""
    start7 = str(date.fromisoformat(as_of) - timedelta(days=7))
    start30 = str(date.fromisoformat(as_of) - timedelta(days=30))
    def window(start):
        r = rows(f"""SELECT avg(ps) AS per_source, avg(br) AS breadth, avg(sources) AS sources
            FROM (SELECT records / greatest(sources, 1) AS ps,
                         sources / greatest(targets, 1) AS br, sources
                  FROM aot.attacks WHERE port = {port}
                    AND date >= '{start}' AND date < '{as_of}' AND date < today())""")
        return r[0] if r else {"per_source": 0, "breadth": 0, "sources": 0}
    w7, w30 = window(start7), window(start30)
    ps7, ps30 = float(w7["per_source"] or 0), float(w30["per_source"] or 0)
    s7, s30 = float(w7["sources"] or 0), float(w30["sources"] or 0)
    ps_ratio = round(ps7 / ps30, 2) if ps30 else 0.0
    src_ratio = round(s7 / s30, 2) if s30 else 0.0
    if ps_ratio >= 1.3 and src_ratio < 1.1:
        signal = "targeted"      # same scanners, hitting harder
    elif src_ratio >= 1.3:
        signal = "wave"          # more scanners joining
    else:
        signal = "mixed"
    return {"per_source_7d": round(ps7, 1), "per_source_30d": round(ps30, 1), "per_source_ratio": ps_ratio,
            "sources_7d": int(s7), "sources_30d": int(s30), "source_ratio": src_ratio, "signal": signal}


def top_sources(n=10):
    """Top source IPs over the last 30 days (ISC /sources). NOTE: not port-specific;ISC warns
    not to use as a blocklist. Used here only as geo/ASN context for the decider."""
    data = isc_get(f"sources/attacks/{n}?json")
    return [d for d in data if isinstance(d, dict) and d.get("ip")][:n]


def ip_geo(ip):
    """ASN/country/network for one IP, cached in aot.ipinfo. The ISC /ip call is slow (~25s)."""
    r = rows(f"SELECT asn, asname, country, network, abuse_contact FROM aot.ipinfo WHERE ip = '{esc(ip)}'")
    if r:
        return r[0]
    d = isc_get(f"ip/{ip}?json").get("ip", {}) or {}
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    db().query(f"""INSERT INTO aot.ipinfo VALUES ('{esc(ip)}', {int(d.get('as') or 0)},
        '{esc(d.get('asname') or '')}', '{esc(d.get('ascountry') or '')}', '{esc(d.get('network') or '')}',
        '{esc(d.get('asabusecontact') or '')}', '{ts}')""")
    return {"asn": d.get("as"), "asname": d.get("asname"), "country": d.get("ascountry"),
            "network": d.get("network"), "abuse_contact": d.get("asabusecontact")}


def cmd_intel(a):
    """Pull the Tier-1 context caches: DShield notable-IP labels + top-source geo/ASN."""
    print("fetching DShield intelfeed (notable IPs + labels)...")
    # intelfeed returns XML (not JSON); parse it without the json decoder.
    import xml.etree.ElementTree as ET
    req = urllib.request.Request(f"{ISC_API}/intelfeed", headers={"User-Agent": ISC_UA})
    with urllib.request.urlopen(req, timeout=180) as r:
        root = ET.fromstring(r.read())
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    db().query("CREATE DATABASE IF NOT EXISTS aot")
    # One batched INSERT (50k single-row inserts would take minutes).
    vals = []
    for e in root.findall("ip"):
        ip = e.findtext("ip")
        desc = e.findtext("description") or ""
        if ip:
            vals.append(f"('{esc(ip)}', '{esc(desc)}', '{ts}')")
    if vals:
        db().query(f"INSERT INTO aot.intel VALUES {','.join(vals)}")
    print(f"  {len(vals)} notable IPs cached in aot.intel")
    if a.no_geo:
        return
    print("fetching top source IPs + geo/ASN (slow, ~25s each; cached afterwards)...")
    try:
        tops = top_sources(5)
    except Exception as e:
        print(f"  top sources unavailable: {e}")
        return
    for t in tops:
        try:
            g = ip_geo(t["ip"])
            print(f"  {t['ip']}: AS{g.get('asn')} {g.get('country')} ({g.get('asname')})")
        except Exception as e:
            print(f"  {t['ip']}: geo lookup failed: {e}")


async def context_agent(lf, port, as_of, fc, allow_lookups=True):
    """CONTEXT agent: intensity (SQL) + top-source geo/ASN + notable-IP label overlap."""
    with obs(lf, name="agent:context", as_type="agent", input={"port": port, "as_of": as_of}) as ag:
        ctx = {"service": PORTS.get(port, str(port)), "intensity": sql_intensity(port, as_of)}
        if allow_lookups:
            try:
                tops = top_sources(10)
                ctx["top_sources"] = [{"ip": t["ip"], "attacks": t.get("attacks")} for t in tops[:5]]
                geo = []
                for t in tops[:3]:
                    try:
                        g = ip_geo(t["ip"])
                        geo.append({"ip": t["ip"], "attacks": t.get("attacks"), "country": g.get("country"),
                                    "asn": g.get("asname"), "network": g.get("network")})
                    except Exception as e:
                        geo.append({"ip": t["ip"], "error": str(e)[:80]})
                ctx["top_source_geo"] = geo
                countries = {}
                for g in geo:
                    if g.get("country"):
                        countries[g["country"]] = countries.get(g["country"], 0) + 1
                ctx["country_distribution"] = countries
                # notable-IP label overlap (are these known scanners/bots?)
                ips = ",".join(f"'{esc(t['ip'])}'" for t in tops[:10])
                try:
                    ctx["notable_source_labels"] = rows(
                        f"SELECT label, count() AS n FROM aot.intel WHERE ip IN ({ips}) GROUP BY label ORDER BY n DESC LIMIT 5")
                except Exception:
                    pass
            except Exception as e:
                ctx["top_sources_error"] = str(e)[:120]
        ag.update(output=ctx)
    return ctx


# ---------------- mitre-mcp ----------------
@contextlib.asynccontextmanager
async def mitre_session():
    from mcp import ClientSession
    import mcp.client.streamable_http as sh
    connect = getattr(sh, "streamable_http_client", None) or getattr(sh, "streamablehttp_client")  # mcp 2.x / 1.x
    try:
        async with connect(MCP_URL) as streams:
            async with ClientSession(streams[0], streams[1]) as s:
                await s.initialize()
                yield s
    except* OSError as eg:
        sys.exit(f"cannot reach mitre-mcp at {MCP_URL}: start it with `mitre-mcp --http --port 8000` ({eg.exceptions[0]})")


async def mitre_call(lf, s, tool, args):
    args = {k: v for k, v in args.items() if v is not None}
    args.setdefault("domain", "enterprise-attack")
    if "limit" in AGENT_TOOLS.get(tool, {}).get("parameters", {}).get("properties", {}):
        args["limit"] = min(int(args.get("limit") or 10), 15)
    with obs(lf, name=f"mitre-mcp.{tool}", as_type="tool", input=args) as t:
        r = await s.call_tool(tool, args)
        text = "".join(getattr(c, "text", "") for c in (r.content or []))
        t.update(output=text[:TOOL_OUTPUT_MAX])
    return text


async def verify_technique(lf, s, tid):
    """Returns the technique name if mitre-mcp knows the ID, else None."""
    text = await mitre_call(lf, s, "get_technique_by_id", {"technique_id": tid})
    try:
        tech = json.loads(text).get("technique") or {}
    except json.JSONDecodeError:
        return None
    return tech.get("name") if tech.get("mitre_id", "").upper() == tid.upper() else None


# ---------------- the agents ----------------
_TOKENS = {"input": 0, "output": 0}   # per-run LLM token usage (cost per run, ground rule: observability)


def reset_tokens():
    _TOKENS["input"] = _TOKENS["output"] = 0


def cost_line(llm_name):
    """Per-run cost line — hackathon ground rule: cost per run must be visible.

    Tokens only, no dollar estimate: the repo carries no documented model
    pricing (landing.html marks €/run as "proof needed — from Mistral Large 4
    prices set in Langfuse"), so we print tokens rather than invent a price.
    """
    return (f"cost: {_TOKENS['input']:,} in / {_TOKENS['output']:,} out tokens "
            f"({llm_name})")


def text_of(content):
    if isinstance(content, str):
        return content
    return "".join(getattr(c, "text", "") or (c.get("text", "") if isinstance(c, dict) else "") for c in content or [])


def parse_json(raw):
    raw = raw.strip()
    m = re.search(r"\{.*\}", raw, re.S)
    return json.loads(m.group(0) if m else raw)


def llm_choice(flag=None):
    """Pick the LLM: --llm, else LLM_PROVIDER, else whichever key is set (Mistral first)."""
    provider = (flag or os.environ.get("LLM_PROVIDER") or "").lower()
    if not provider:
        provider = "mistral" if os.environ.get("MISTRAL_API_KEY") else "anthropic" if os.environ.get("ANTHROPIC_API_KEY") else ""
    if provider == "mistral":
        return provider, os.environ.get("MISTRAL_MODEL", "mistral-large-4")
    if provider == "anthropic":
        return provider, os.environ.get("ANTHROPIC_MODEL", "claude-opus-5-5")
    sys.exit("no LLM configured: set MISTRAL_API_KEY or ANTHROPIC_API_KEY in .env, or use --offline")


async def run_tool(lf, s, name, args):
    if name in AGENT_TOOLS:
        return (await mitre_call(lf, s, name, args))[:TOOL_OUTPUT_MAX]
    return json.dumps({"error": f"unknown tool {name}"})


async def orchestrator_plan(lf, port, as_of, offline):
    """ORCHESTRATOR: Mistral Large 4 plans which agent takes which step (logged as a span)."""
    fixed = {"plan": [{"agent": "forecaster", "step": f"Timestral forecast for {PORTS.get(port, port)} as of {as_of}"},
                      {"agent": "context", "step": "ATT&CK techniques + geo/ASN/intensity evidence"},
                      {"agent": "decider", "step": "prescription with uncertainty, or stop and ask"}],
             "rationale": "fixed pipeline (offline: no LLM call)"}
    if offline:
        with obs(lf, name="agent:orchestrator", as_type="agent", input={"port": port, "as_of": as_of}) as ag:
            ag.update(output=fixed)
        return fixed
    provider, model = llm_choice()
    with obs(lf, name="agent:orchestrator", as_type="agent", input={"port": port, "as_of": as_of}) as ag:
        try:
            if provider == "anthropic":
                import anthropic
                client = anthropic.Anthropic()
                res = client.beta.messages.create(model=model, max_tokens=2000, system=ORCH_SYSTEM,
                    messages=[{"role": "user", "content": f"Service: {PORTS.get(port, port)} (port {port}). Date: {as_of}."}],
                    output_config={"effort": os.environ.get("ANTHROPIC_EFFORT", "high")})
                raw = "".join(b.text for b in res.content if b.type == "text")
            else:
                from mistralai.client import Mistral
                client = Mistral(api_key=os.environ["MISTRAL_API_KEY"])
                res = client.chat.complete(model=model, temperature=0.2,
                    messages=[{"role": "system", "content": ORCH_SYSTEM},
                              {"role": "user", "content": f"Service: {PORTS.get(port, port)} (port {port}). Date: {as_of}."}])
                raw = text_of(res.choices[0].message.content)
            plan = parse_json(raw)
            u = getattr(res, "usage", None)
            if u is not None:  # orchestrator call counts toward per-run cost
                _TOKENS["input"] += getattr(u, "prompt_tokens", 0) or getattr(u, "input_tokens", 0) or 0
                _TOKENS["output"] += getattr(u, "completion_tokens", 0) or getattr(u, "output_tokens", 0) or 0
            ag.update(output=plan)
            return plan
        except Exception as e:
            fallback = dict(fixed, rationale=f"orchestrator failed ({e}); using fixed pipeline")
            ag.update(output=fallback)
            return fallback


async def decide_mistral(lf, s, fc, ctx, model):
    from mistralai.client import Mistral
    client = Mistral(api_key=os.environ["MISTRAL_API_KEY"])
    tools = [{"type": "function", "function": {"name": n, **spec}} for n, spec in AGENT_TOOLS.items()]
    messages = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": json.dumps({"forecast": fc, "context": ctx})}]
    for step in range(6):
        with obs(lf, name=f"decider-mistral-{step}", as_type="generation", model=model, input=messages) as g:
            res = client.chat.complete(model=model, messages=messages, tools=tools, tool_choice="auto", temperature=0.2)
            msg = res.choices[0].message
            g.update(output=msg.model_dump() if hasattr(msg, "model_dump") else str(msg),
                     usage_details={"input": res.usage.prompt_tokens, "output": res.usage.completion_tokens})
            # count every call (tool-use steps included) so _TOKENS = full-run cost
            _TOKENS["input"] += res.usage.prompt_tokens
            _TOKENS["output"] += res.usage.completion_tokens
        if msg.tool_calls:
            messages.append({"role": "assistant", "content": text_of(msg.content), "tool_calls": [
                {"id": tc.id, "type": "function", "function": {"name": tc.function.name, "arguments":
                 tc.function.arguments if isinstance(tc.function.arguments, str) else json.dumps(tc.function.arguments)}}
                for tc in msg.tool_calls]})
            for tc in msg.tool_calls:
                args = tc.function.arguments
                args = json.loads(args) if isinstance(args, str) else (args or {})
                out = await run_tool(lf, s, tc.function.name, args)
                messages.append({"role": "tool", "name": tc.function.name, "tool_call_id": tc.id, "content": out})
            continue
        return parse_json(text_of(msg.content))
    raise RuntimeError("agent gave no final answer in 6 steps")


# Models that accept the server-side refusal fallback (a SOC prompt can trip the cyber classifier).
ANTHROPIC_FALLBACK_MODELS = {"claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5", "claude-fable-5-2", "claude-fable-5-1"}


async def decide_anthropic(lf, s, fc, ctx, model):
    import anthropic
    client = anthropic.Anthropic()   # ANTHROPIC_API_KEY, or an `ant auth login` profile
    tools = [{"name": n, "description": spec["description"], "input_schema": spec["parameters"]} for n, spec in AGENT_TOOLS.items()]
    extra = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"} if model in ANTHROPIC_FALLBACK_MODELS else {}
    messages = [{"role": "user", "content": json.dumps({"forecast": fc, "context": ctx})}]
    for step in range(6):
        with obs(lf, name=f"decider-claude-{step}", as_type="generation", model=model, input=messages) as g:
            res = client.beta.messages.create(
                model=model, max_tokens=16000, system=SYSTEM, messages=messages, tools=tools,
                output_config={"effort": os.environ.get("ANTHROPIC_EFFORT", "high")}, **extra)
            g.update(output=res.model_dump(), usage_details={"input": res.usage.input_tokens, "output": res.usage.output_tokens})
            # count every call (tool-use steps included) so _TOKENS = full-run cost
            _TOKENS["input"] += res.usage.input_tokens
            _TOKENS["output"] += res.usage.output_tokens
        if res.stop_reason == "refusal":
            raise RuntimeError(f"model refused (category {getattr(res.stop_details, 'category', None)})")
        if res.stop_reason == "tool_use":
            # Pass the whole content back unchanged: thinking blocks must be kept for the next turn.
            messages.append({"role": "assistant", "content": res.content})
            results = [{"type": "tool_result", "tool_use_id": b.id, "content": await run_tool(lf, s, b.name, b.input or {})}
                       for b in res.content if b.type == "tool_use"]
            messages.append({"role": "user", "content": results})
            continue
        if res.stop_reason == "max_tokens":
            raise RuntimeError("answer cut off at max_tokens")
        return parse_json("".join(b.text for b in res.content if b.type == "text"))
    raise RuntimeError("agent gave no final answer in 6 steps")


async def decide_llm(lf, s, fc, ctx, llm):
    provider, model = llm
    return await (decide_anthropic if provider == "anthropic" else decide_mistral)(lf, s, fc, ctx, model)


def decide_offline(fc, port):
    """Fixed rule, for testing without an LLM key: escalate if the forecast peak (p90) is
    more than 1.5x last week's average."""
    peak = max(d["p90"] for d in fc["forecast_next_7"])
    avg = fc["last_7_average"]
    up = peak > 1.5 * avg
    return {"action": "raise_alert_level" if up else "no_change",
            "reason": f"[offline rule] forecast p90 peak {peak:,} vs last-7-day average {avg:,}",
            "techniques": OFFLINE_TECHNIQUES.get(port, OFFLINE_TECHNIQUES_DEFAULT), "mitigations": [], "confidence": "low"}


async def guardrail(lf, s, p):
    """Deterministic checks. Every ATT&CK ID is re-checked through mitre-mcp."""
    errors, verified = [], {}
    with obs(lf, name="guardrail", as_type="guardrail", input=p) as gr:
        if p.get("action") not in ACTIONS:
            errors.append(f"unknown action {p.get('action')!r}")
        if not re.search(r"\d", str(p.get("reason", ""))):
            errors.append("reason cites no number")
        if p.get("action") == "ask_human" and not str(p.get("question", "")).strip():
            errors.append("ask_human without a question")
        techs = p.get("techniques") or []
        if not techs:
            errors.append("no ATT&CK technique")
        for tid in techs:
            name = await verify_technique(lf, s, str(tid))
            if name:
                verified[tid] = name
            else:
                errors.append(f"unknown ATT&CK ID {tid}")
        gr.update(output={"errors": errors, "verified": verified})
    return errors, verified


async def run_once(lf, port, as_of, offline, kind, llm=None):
    pid = uuid.uuid4().hex[:8]
    reset_tokens()
    llm_name = "offline-rule" if offline else "/".join(llm)
    async with mitre_session() as s:
        with obs(lf, name="ahead-of-the-attack", as_type="agent", input={"port": port, "as_of": as_of, "kind": kind, "llm": llm_name}) as root:
            # 1. ORCHESTRATOR plans the run.
            plan = await orchestrator_plan(lf, port, as_of, offline)
            # 2. FORECASTER: Timestral over ClickHouse SQL.
            with obs(lf, name="agent:forecaster", as_type="agent", input={"port": port, "as_of": as_of, "horizon": H}) as t:
                fc = forecast(port, as_of)
                t.update(output=fc)
            # 3. CONTEXT: ATT&CK-adjacent evidence (intensity SQL + geo/ASN + labels).
            ctx = await context_agent(lf, port, as_of, fc, allow_lookups=not offline)
            # 4. DECIDER: prescription (or stop and ask).
            if offline:
                proposal = decide_offline(fc, port)
            else:
                try:
                    proposal = await decide_llm(lf, s, fc, ctx, llm)
                except (json.JSONDecodeError, RuntimeError) as e:
                    proposal = {"action": None, "reason": f"agent error: {e}", "techniques": []}
            errors, verified = await guardrail(lf, s, proposal)
            trace_id = lf.get_current_trace_id() if lf else None
            root.update(output={"id": pid, "proposal": proposal, "errors": errors, "verified": verified, "plan": plan})
    st = "invalid" if errors else ("eval" if kind == "eval" else "pending")
    log_event(pid, st, "agent", {"port": port, "as_of": as_of, "proposal": proposal, "errors": errors,
                                 "verified": verified, "forecast": fc, "context": ctx, "plan": plan,
                                 "trace_id": trace_id, "offline": offline, "llm": llm_name,
                                 "tokens": dict(_TOKENS)})
    return {"id": pid, "status": st, "llm": llm_name, "proposal": proposal, "errors": errors,
            "verified": verified, "trace_id": trace_id, "plan": plan, "tokens": dict(_TOKENS)}


def cmd_forecast(a):
    """Forecast-only path: Timestral + ClickHouse, no LLM, no mitre-mcp.
    --all loops every port that has fresh data (max(date) >= yesterday)."""
    as_of = a.as_of or str(date.today())
    ports = sorted(PORTS) if a.all else [a.port]
    ok, fail = 0, 0
    for p in ports:
        try:
            res = forecast(p, as_of)
            ok += 1
            print(f"port {p}: forecast logged (p90 peak ratio {res['p90_peak_vs_last_7_average']}x)")
        except SystemExit as e:
            fail += 1
            print(f"port {p}: skipped ({e})")
        except Exception as e:
            fail += 1
            print(f"port {p}: FAILED ({e})")
    print(f"forecast: {ok} ok, {fail} skipped/failed (as_of {as_of})")
    if fail and not ok:
        sys.exit(1)


def cmd_propose(a):
    ports = sorted(PORTS) if getattr(a, "all", False) else [a.port]
    lf = tracer()
    llm = None if a.offline else llm_choice(a.llm)
    outs = []
    for p in ports:
        out = asyncio.run(run_once(lf, p, a.as_of or str(date.today()), a.offline, "live", llm))
        # per-run cost, orchestrator + all agents (full-run tokens live in out["tokens"])
        print(cost_line(llm_name=out["llm"]), flush=True)
        outs.append(out)
    if lf:
        lf.flush()
    print(json.dumps(outs if len(outs) > 1 else outs[0], indent=2))


# ---------------- human gate ----------------
def cmd_decide(a, decision):
    st = status(a.id)
    if st != "pending":
        sys.exit(f"refused: proposal {a.id} is {st!r}, not pending")
    if not sys.stdin.isatty():
        sys.exit("refused: a human decides from an interactive terminal")
    p = proposal_payload(a.id)
    print(json.dumps({"as_of": p["as_of"], "port": p["port"], **p["proposal"], "verified": p["verified"]}, indent=2))
    if p["proposal"].get("action") == "ask_human":
        print("\nThis proposal is a QUESTION, not a recommendation. Answer it with:\n"
              f"  python aot_agent_full.py answer {a.id} --by {a.by} --text \"...\"\n"
              "then approve or reject the (revised) proposal.")
    verb = {"approved": "approve", "rejected": "reject"}[decision]
    typed = input(f"Type '{verb} {a.id}' to confirm: ").strip()
    if typed != f"{verb} {a.id}":
        sys.exit("not confirmed: nothing recorded")
    log_event(a.id, decision, f"human:{a.by}", {})
    print(f"{a.id}: {decision} by {a.by}")


def cmd_answer(a):
    """Record the operator's answer to an ask_human proposal (the decider stopped and asked)."""
    st = status(a.id)
    if st not in ("pending", "eval"):
        sys.exit(f"refused: proposal {a.id} is {st!r}, not awaiting an answer")
    p = proposal_payload(a.id)
    q = p["proposal"].get("question")
    log_event(a.id, "answered", f"human:{a.by}", {"question": q, "answer": a.text})
    print(f"{a.id}: answer recorded ({'question was: ' + q if q else 'no question on file'}).")
    print("The proposal is still pending; approve or reject it once you have acted on the answer.")


def cmd_execute(a):
    st = status(a.id)
    if st != "approved":
        sys.exit(f"refused: proposal {a.id} is {st!r}; only approved proposals run")
    action = proposal_payload(a.id)["proposal"]["action"]
    log_event(a.id, "executed_dry_run", "system", {"action": action})
    print(f"DRY RUN: would apply {action!r}. Nothing was changed.")


# ---------------- evaluation ----------------
def judge(p):
    """Was the action justified by what happened in the 7 days after as_of?"""
    port, as_of = p["port"], p["as_of"]
    end = str(date.fromisoformat(as_of) + timedelta(days=H))
    act = rows(f"SELECT date, records FROM aot.attacks WHERE port = {port} AND date >= '{as_of}' AND date < '{end}' AND date < today() ORDER BY date")
    if len(act) < H:
        return None
    actual = [int(r["records"]) for r in act]
    base = p["forecast"]["last_7_average"]
    elevated = max(actual) > ELEVATED * base
    escalated = p["proposal"].get("action") in ESCALATING
    fc = p["forecast"]["forecast_next_7"]
    covered = sum(f["p10"] <= v <= f["p90"] for f, v in zip(fc, actual)) / H
    return {"justified": int(escalated == elevated), "escalated": escalated, "elevated": elevated,
            "peak_actual": max(actual), "last_7_average": base, "band_coverage": round(covered, 2)}


def push_score(lf, trace_id, j):
    if lf and trace_id:
        lf.create_score(name="action_justified", value=j["justified"], trace_id=trace_id,
                        comment=f"escalated={j['escalated']} elevated={j['elevated']} peak={j['peak_actual']:,} base={j['last_7_average']:,}")
        lf.create_score(name="band_coverage", value=j["band_coverage"], trace_id=trace_id)


def cmd_score(a):
    p = proposal_payload(a.id)
    j = judge(p)
    if j is None:
        sys.exit("not enough actuals yet: need the 7 days after as-of")
    lf = tracer()
    push_score(lf, p.get("trace_id"), j)
    log_event(a.id, "scored", "system", j)
    if lf:
        lf.flush()
    print(json.dumps(j, indent=2))


def eval_summary(scored, invalid=0):
    """Hit rate, plus the split by week type and two trivial baselines to compare against."""
    n = len(scored)
    elevated = [j for j in scored if j["elevated"]]
    normal = [j for j in scored if not j["elevated"]]
    return "\n".join([
        f"action justified: {sum(j['justified'] for j in scored)}/{n}"
        f"  ·  band coverage: {np.mean([j['band_coverage'] for j in scored]):.0%} (target 80%)"
        f"  ·  invalid: {invalid}",
        f"  elevated weeks caught: {sum(j['escalated'] for j in elevated)}/{len(elevated)}"
        f"  ·  false alarms on normal weeks: {sum(j['escalated'] for j in normal)}/{len(normal)}",
        f"  baselines: always escalate {len(elevated)}/{n}  ·  never escalate {len(normal)}/{n}",
    ])


def holdout(port, days=30):
    """Mirror the jury's hidden holdout: forecast the most recent verifiable window day by day
    (as-of dates whose full 7-day actuals already exist) and report forecast error HONESTLY.
    No LLM: this measures the FORECAST (Timestral), which is what the holdout scores."""
    last = rows(f"SELECT max(date) AS d FROM aot.attacks WHERE port = {port} AND date < today()")[0]["d"]
    end = date.fromisoformat(str(last)) - timedelta(days=H - 1)   # last as-of with 7 full actual days
    start = end - timedelta(days=days - 1)
    print(f"holdout: port {port}, as-of {start} .. {end} ({days} dates), Timestral "
          f"({os.environ.get('TIMESTRAL_MODEL', 'mistralai/Timestral-123M')}), no LLM")
    results = []
    d = start
    while d <= end:
        as_of = str(d)
        try:
            fc = forecast(port, as_of)   # also logs to aot.forecasts
        except SystemExit:
            d += timedelta(days=1)
            continue
        win = rows(f"SELECT date, records FROM aot.attacks WHERE port = {port} AND date >= '{as_of}' "
                   f"AND date <= '{date.fromisoformat(as_of) + timedelta(days=H - 1)}' AND date < today() ORDER BY date")
        if len(win) < H:
            d += timedelta(days=1)
            continue
        actual = [int(r["records"]) for r in win]
        fc7 = fc["forecast_next_7"]
        errs = [abs(f["median"] - a) for f, a in zip(fc7, actual)]
        ape = [abs(f["median"] - a) / a for f, a in zip(fc7, actual) if a]
        covered = sum(f["p10"] <= a <= f["p90"] for f, a in zip(fc7, actual)) / H
        results.append({"as_of": as_of, "mae": round(float(np.mean(errs))), "mape": round(float(np.mean(ape)), 3),
                        "coverage": round(covered, 2), "peak_actual": max(actual), "peak_fc_p90": max(f["p90"] for f in fc7)})
        print(f"  {as_of}  MAE {results[-1]['mae']:>9,}  MAPE {results[-1]['mape']:>6.1%}  "
              f"band {results[-1]['coverage']:>4.0%}  peak actual {results[-1]['peak_actual']:>9,}")
        d += timedelta(days=1)
    if not results:
        sys.exit("no verifiable holdout window (not enough actuals)")
    print("\n" + "=" * 60)
    print(f"holdout over {len(results)} unseen as-of dates:")
    print(f"  mean MAE:        {np.mean([r['mae'] for r in results]):,.0f} reports/day")
    print(f"  mean MAPE:       {np.mean([r['mape'] for r in results]):.1%}")
    print(f"  mean band cover: {np.mean([r['coverage'] for r in results]):.0%} (p10-p90, target 80%)")
    print("  (every forecast above is logged in aot.forecasts with model + timestamp)")
    return results


def cmd_eval(a):
    if a.holdout:
        holdout(a.port, a.days)
        return
    lf = tracer()
    d, end = date.fromisoformat(a.date_from), date.fromisoformat(a.date_to)
    llm = None if a.offline else llm_choice(a.llm)
    print(f"llm: {'offline rule' if a.offline else '/'.join(llm)}")
    results = []
    while d <= end:
        for _ in range(a.repeat):
            r = asyncio.run(run_once(lf, a.port, str(d), a.offline, "eval", llm))
            j = judge(proposal_payload(r["id"])) if r["status"] == "eval" else None
            if j:
                push_score(lf, r["trace_id"], j)
                log_event(r["id"], "scored", "system", j)
            results.append((str(d), r, j))
            act = r["proposal"].get("action")
            print(f"{d}  {act or 'INVALID':<24} " + (f"peak {j['peak_actual']:>10,} vs base {j['last_7_average']:>10,}  "
                  f"{'elevated' if j['elevated'] else 'normal  '}  justified={j['justified']}" if j else f"errors={r['errors']}"))
        d += timedelta(days=a.every)
    scored = [j for _, _, j in results if j]
    if scored:
        print("\n" + eval_summary(scored, invalid=sum(1 for *_, j in results if j is None)))
    if a.repeat > 1:
        by_day = {}
        for day, r, _ in results:
            by_day.setdefault(day, []).append(r["proposal"].get("action"))
        same = sum(len(set(v)) == 1 for v in by_day.values())
        print(f"consistency: same action on all {a.repeat} runs for {same}/{len(by_day)} dates")
    if lf:
        lf.flush()


def cmd_log(_):
    print(db().query("SELECT id, ts, event, actor FROM aot.events ORDER BY ts", "PrettyCompactMonoBlock").bytes().decode())


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Ahead of the Attack")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("load")
    i = sub.add_parser("intel")
    i.add_argument("--no-geo", action="store_true", help="skip the slow per-IP geo/ASN lookups")
    p = sub.add_parser("propose")
    p.add_argument("--port", type=int, default=23, choices=sorted(PORTS))
    p.add_argument("--all", action="store_true", help="forecast/propose for ALL 21 ports, one by one")
    p.add_argument("--as-of", help="replay a past date, YYYY-MM-DD (default: today)")
    p.add_argument("--offline", action="store_true")
    p.add_argument("--llm", choices=["mistral", "anthropic"], help="default: LLM_PROVIDER, else whichever API key is set")
    f = sub.add_parser("forecast")
    f.add_argument("--port", type=int, default=23, choices=sorted(PORTS))
    f.add_argument("--all", action="store_true", help="forecast ALL ports that have fresh data")
    f.add_argument("--as-of", help="replay a past date, YYYY-MM-DD (default: today)")
    for d in ("approve", "reject"):
        x = sub.add_parser(d); x.add_argument("id"); x.add_argument("--by", required=True)
    x = sub.add_parser("answer"); x.add_argument("id"); x.add_argument("--by", required=True); x.add_argument("--text", required=True)
    sub.add_parser("execute").add_argument("id")
    sub.add_parser("score").add_argument("id")
    e = sub.add_parser("eval")
    e.add_argument("--port", type=int, default=23, choices=sorted(PORTS))
    e.add_argument("--from", dest="date_from")
    e.add_argument("--to", dest="date_to")
    e.add_argument("--every", type=int, default=7)
    e.add_argument("--repeat", type=int, default=1)
    e.add_argument("--offline", action="store_true")
    e.add_argument("--llm", choices=["mistral", "anthropic"], help="default: LLM_PROVIDER, else whichever API key is set")
    e.add_argument("--holdout", action="store_true", help="jury-style unseen-window backtest (ignores --from/--to)")
    e.add_argument("--days", type=int, default=30, help="holdout window length in as-of dates (default 30)")
    sub.add_parser("log")
    a = ap.parse_args()
    if a.cmd == "eval" and not a.holdout and not (a.date_from and a.date_to):
        ap.error("eval needs --from and --to (or --holdout)")
    {"load": cmd_load, "intel": cmd_intel, "propose": cmd_propose, "forecast": cmd_forecast,
     "execute": cmd_execute, "score": cmd_score,
     "eval": cmd_eval, "log": cmd_log, "approve": lambda a: cmd_decide(a, "approved"),
     "reject": lambda a: cmd_decide(a, "rejected"), "answer": cmd_answer}[a.cmd](a)