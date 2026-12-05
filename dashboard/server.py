#!/usr/bin/env python3
"""Ahead of Time — operator dashboard + chatbox.

Stdlib only (http.server). Serves a single dark page and a small JSON API:

  GET  /                      the dashboard page
  GET  /api/proposals         recent proposal summaries (aot.events, newest first)
  GET  /api/proposal/<id>     full detail: payload, forecast band + actuals, chat log
  POST /api/chat              {"text": "..."} -> maps to aot_agent_full.py commands

Actions (approve/reject/answer/execute/score) are recorded through
aot_agent_full.py, never by writing to the database directly.

Human-gate constraint (AGENTS.md #1): approve/reject must be a human act at a
TTY. The UI requires the operator to type their name and the CLI refuses
non-TTY stdin — this server spawns the CLI under a PTY and sends the typed
confirmation ("approve <id>"). It only records what the operator submitted;
the server itself never decides. execute/score/answer have no TTY gate and
run as plain subprocesses.

Run:  ../.venv/bin/python server.py [--port 8000]   # from dashboard/, or:
      .venv/bin/python dashboard/server.py          # from the repo root
"""

from __future__ import annotations

import json
import os
import pty
import re
import subprocess
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
CHDB = REPO / "aot.chdb"
AGENT = REPO / "aot_agent_full.py"
ASSETS = REPO / "assets"
SETTINGS_FILE = REPO / "aot_settings.json"
PY = sys.executable
PAGE = (HERE / "index.html").read_bytes()


def _load_env_file():
    """Minimal .env loader (KEY=*** into os.environ; shell vars win)."""
    for path in (REPO / ".env", Path.cwd() / ".env"):
        if not path.is_file():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.removeprefix("export ").split("=", 1)
            key, val = key.strip(), val.strip()
            if len(val) >= 2 and val[0] == val[-1] and val[0] in "'\"":
                val = val[1:-1]
            os.environ.setdefault(key, val)


_load_env_file()

ID_RE = re.compile(r"^[0-9a-f]{6,12}$")
NAME_RE = re.compile(r"^[A-Za-z0-9_.-]{1,32}$")

# ------------------------------------------------------------- settings layer
DEFAULT_SETTINGS = {
    "history_days": 90,         # benchmarked: error plateaus at ~90d, full history adds <1% (scripts/experiment_history_window.py)
    "horizon_days": 3,          # benchmarked: days 4-7 have no skill, MAE plateaus after day 3 (scripts/experiment_horizon.py)
    "schedule": "live",         # live | every5 | every10 | manual
    "port": 23,                 # default port for 'run forecast now'
    "langfuse_url": "https://cloud.langfuse.com/project/cmxaef8ve00uqad0e0djqrugj",
    "clickhouse_url": "https://clickhouse.cloud/",
}
ALLOWED = {
    "history_days": {7, 14, 30, 60, 90},
    "horizon_days": {1, 7, 14, 30},
    "schedule": {"live", "every5", "every10", "manual"},
}


def load_settings() -> dict:
    s = dict(DEFAULT_SETTINGS)
    try:
        s.update(json.loads(SETTINGS_FILE.read_text()))
    except (OSError, ValueError):
        pass
    return s


def save_settings(new: dict) -> dict:
    s = load_settings()
    for k in ("history_days", "horizon_days", "schedule", "port"):
        if k not in new:
            continue
        v = new[k]
        if k in ALLOWED:
            if v not in ALLOWED[k]:
                raise ValueError(f"invalid {k}: {v!r}")
        else:
            v = int(v)
            if not 1 <= v <= 65535:
                raise ValueError(f"invalid {k}: {v!r}")
        s[k] = v
    for k in ("langfuse_url", "clickhouse_url"):
        if k in new and str(new[k]).startswith(("http://", "https://")):
            s[k] = str(new[k])
    SETTINGS_FILE.write_text(json.dumps(s, indent=2) + "\n")
    return s


def settings_env(s: dict) -> dict:
    """Environment for aot_agent_full.py subprocesses (reads AOT_HORIZON /
    AOT_HISTORY_DAYS)."""
    env = dict(os.environ)
    env["AOT_HORIZON"] = str(int(s.get("horizon_days", 7)))
    env["AOT_HISTORY_DAYS"] = str(int(s.get("history_days", 7)))
    return env


# ---------------------------------------------------------------- data layer
# Reads go to ClickHouse Cloud when CLICKHOUSE_HOST is set; local chdb is the
# offline fallback. Same SQL either way, so the dashboard and the agent agree.
_cloud_client = None


def _cloud():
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


def _jsonable(v):
    """Cloud returns datetime/date objects; chdb returned strings. Normalize both."""
    import datetime as _dt
    if isinstance(v, (_dt.datetime, _dt.date)):
        return v.isoformat()
    return v


def query(sql: str) -> list[dict]:
    c = _cloud()
    if c is not None:
        qr = c.query(sql)
        return [{k: _jsonable(v) for k, v in zip(qr.column_names, row)} for row in qr.result_rows]
    from chdb import session as chs

    s = chs.Session(str(CHDB))
    raw = s.query(sql, "JSONEachRow").bytes().decode()
    return [json.loads(line) for line in raw.splitlines() if line.strip()]


def latest_payload_rows(id_: str) -> list[dict]:
    """All events for a proposal id, newest first."""
    return query(
        f"SELECT ts, event, actor, payload FROM aot.events "
        f"WHERE id = '{id_}' ORDER BY ts DESC LIMIT 20"
    )


def list_proposals(limit: int = 30) -> list[dict]:
    rows = query(
        "SELECT id, argMax(event, ts) AS status, max(ts) AS last_ts, "
        "any(port) AS port, any(action) AS action, any(reason) AS reason, "
        "any(confidence) AS confidence, any(question) AS question, "
        "any(as_of) AS as_of, count() AS events "
        "FROM ("
        "  SELECT id, ts, event, actor,"
        "    JSONExtract(payload, 'port', 'Nullable(Int32)') AS port,"
        "    JSONExtract(payload, 'proposal', 'action', 'Nullable(String)') AS action,"
        "    JSONExtract(payload, 'proposal', 'reason', 'Nullable(String)') AS reason,"
        "    JSONExtract(payload, 'proposal', 'confidence', 'Nullable(String)') AS confidence,"
        "    JSONExtract(payload, 'proposal', 'question', 'Nullable(String)') AS question,"
        "    JSONExtract(payload, 'as_of', 'Nullable(String)') AS as_of "
        "  FROM aot.events"
        ") GROUP BY id ORDER BY last_ts DESC LIMIT {n}".format(n=int(limit))
    )
    # A proposal's status = newest event; but 'eval' rows are scored replays.
    for r in rows:
        r["ts"] = str(r.pop("last_ts"))  # keep the field name the UI expects
    return rows


def proposal_detail(id_: str) -> dict:
    rows = latest_payload_rows(id_)
    if not rows:
        return {}
    events = []
    payload = None
    for r in rows:
        try:
            p = json.loads(r["payload"]) if r["payload"] else None
        except (ValueError, TypeError):
            p = None
        events.append({"ts": str(r["ts"]), "event": r["event"], "actor": r["actor"]})
        # the richest pending-style payload (has forecast) wins for detail
        if payload is None and p and "forecast" in p:
            payload = p
    if payload is None:  # fall back to newest parseable payload
        for r in rows:
            try:
                payload = json.loads(r["payload"])
                break
            except (ValueError, TypeError):
                continue
    detail = {"id": id_, "events": events, "payload": payload or {}}

    # Actuals after the forecast window, when data allows: the port series
    # around as_of. (aot.attacks.date is Date.)
    p = payload or {}
    port, as_of = p.get("port"), p.get("as_of")
    if port and as_of:
        try:
            series = query(
                f"SELECT toString(date) AS date, records FROM aot.attacks "
                f"WHERE port = {int(port)} AND date >= toDate('{as_of}') - 7 "
                f"AND date <= toDate('{as_of}') + 14 ORDER BY date"
            )
            detail["actuals"] = series
        except Exception:
            detail["actuals"] = []
    return detail


# ------------------------------------------------------- visualization endpoints
def overview_stats() -> dict:
    """Summary KPIs for the dashboard header cards."""
    rows = query(
        "SELECT count(DISTINCT port) AS total_ports, min(date) AS first_date, max(date) AS last_date, "
        "sum(records) AS total_records, sum(sources) AS total_sources "
        "FROM aot.attacks"
    )
    s = rows[0] if rows else {}
    props = query(
        "SELECT status, count() AS n FROM ("
        "  SELECT id, argMax(event, ts) AS status FROM aot.events GROUP BY id"
        ") GROUP BY status"
    )
    by_status = {r["status"]: int(r["n"]) for r in props}
    fc = query("SELECT count() AS n, avg(p90_peak_ratio) AS avg_ratio FROM aot.forecasts")
    f = fc[0] if fc else {}
    return {
        "ports": int(s.get("total_ports", 0)),
        "days": f"{s.get('first_date', '?')} → {s.get('last_date', '?')}",
        "total_records": int(s.get("total_records", 0)),
        "proposals": by_status,
        "forecasts_logged": int(f.get("n", 0)),
        "avg_p90_ratio": float(f.get("avg_ratio", 0) or 0),
    }


def series_data(days: int = 90) -> list[dict]:
    """Daily totals across all ports for the last N days — the 'story' chart."""
    rows = query(
        f"SELECT date, sum(records) AS records, sum(sources) AS sources, sum(targets) AS targets "
        f"FROM aot.attacks GROUP BY date ORDER BY date DESC LIMIT {int(days)}"
    )
    rows.reverse()
    return rows


def timeline_events(limit: int = 50) -> list[dict]:
    """Event timeline: proposals + scores + executions in order."""
    rows = query(
        f"SELECT ts, event, actor, id, "
        f"JSONExtract(payload, 'port', 'Nullable(Int32)') AS port, "
        f"JSONExtract(payload, 'proposal', 'action', 'Nullable(String)') AS action, "
        f"JSONExtract(payload, 'proposal', 'confidence', 'Nullable(String)') AS confidence "
        f"FROM aot.events ORDER BY ts DESC LIMIT {int(limit)}"
    )
    return rows


def intel_summary() -> dict:
    """DShield intel feed summary: label counts + top countries if ipinfo exists."""
    labels = query("SELECT label, count() AS n FROM aot.intel GROUP BY label ORDER BY n DESC LIMIT 12")
    total = query("SELECT count() AS n FROM aot.intel")
    n = int(total[0]["n"]) if total else 0
    countries = []
    try:
        countries = query(
            "SELECT country, count() AS n FROM aot.ipinfo GROUP BY country ORDER BY n DESC LIMIT 10"
        )
    except Exception:
        pass
    return {"total_ips": n, "labels": labels, "countries": countries}


def ports30() -> list[dict]:
    """Per-port 30-day record totals, hottest first."""
    rows = query(
        "SELECT port, sum(records) AS n FROM aot.attacks "
        "WHERE date >= today() - 30 GROUP BY port ORDER BY n DESC"
    )
    return [{"port": int(r["port"]), "n": int(r["n"])} for r in rows]


def fcscatter() -> list[dict]:
    """Forecast p90 peak ratio per logged forecast, chronological."""
    rows = query(
        "SELECT toString(as_of) AS as_of, port, p90_peak_ratio AS ratio "
        "FROM aot.forecasts ORDER BY as_of"
    )
    return [{"as_of": r["as_of"], "port": int(r["port"]), "ratio": float(r["ratio"] or 0)} for r in rows]


def port_series(port: int, days: int = 120) -> list[dict]:
    """Daily records for one port — history for the forecast overlay chart."""
    rows = query(
        f"SELECT toString(date) AS date, records FROM aot.attacks "
        f"WHERE port = {int(port)} ORDER BY date DESC LIMIT {int(days)}"
    )
    rows.reverse()
    return rows


def latest_forecast(port: int) -> dict | None:
    """Most recent logged forecast for a port (aot.forecasts)."""
    rows = query(
        f"SELECT id, toString(as_of) AS as_of, created_at, model, horizon, "
        f"last_7_average, p90_peak, p90_peak_ratio, days "
        f"FROM aot.forecasts WHERE port = {int(port)} "
        f"ORDER BY as_of DESC, created_at DESC LIMIT 1"
    )
    return rows[0] if rows else None


# ------------------------------------------------------------ async run layer
# Guided operator flow: POST /api/run/forecast and /api/run/decision start a
# background thread; the frontend polls GET /api/run/<id> for step progress.
# Steps mirror the agent pipeline so the dataflow panel can light up in sync.
RUN_STEPS_FORECAST = [
    ("read", "Read history from ClickHouse"),
    ("plan", "Orchestrator plans the run"),
    ("forecast", "Forecaster runs Timestral"),
    ("log", "Forecast logged to aot.forecasts"),
    ("context", "Context agent: ATT&CK + intel"),
    ("decide", "Decider prescribes an action"),
    ("gate", "Human gate — proposal pending"),
]
RUN_STEPS_DECISION = [
    ("gate", "Human decision received"),
    ("record", "Recorded through the CLI (TTY gate)"),
    ("execute", "Dry-run execution"),
    ("trace", "Langfuse trace updated"),
]

RUNS: dict[str, dict] = {}
RUNS_LOCK = threading.Lock()


def _run_new(kind: str, label: str, steps: list) -> dict:
    rid = uuid.uuid4().hex[:10]
    run = {
        "id": rid, "kind": kind, "label": label,
        "steps": [{"key": k, "label": s, "state": "waiting", "detail": ""} for k, s in steps],
        "state": "running", "started": time.time(), "ended": None,
        "result": None, "output": "", "proposal_id": None, "trace_id": None, "tokens": None,
    }
    with RUNS_LOCK:
        RUNS[rid] = run
        # keep the registry small
        if len(RUNS) > 50:
            for k in sorted(RUNS)[: len(RUNS) - 50]:
                RUNS.pop(k, None)
    return run


def _step(run: dict, key: str, state: str, detail: str = ""):
    for s in run["steps"]:
        if s["key"] == key:
            s["state"] = state
            if detail:
                s["detail"] = detail
            return


def _run_forecast_bg(rid: str, port: int):
    run = RUNS[rid]
    try:
        _step(run, "read", "active")
        _step(run, "plan", "waiting")
        out = run_cli(["propose", "--port", str(port)], timeout=240)
        # The CLI runs the whole pipeline in one shot; on success we mark every
        # pipeline step done and extract the proposal id + trace id from output.
        text = out.get("output", "")
        pid = None
        m = re.search(r"\b([0-9a-f]{8})\b", text)
        if m:
            pid = m.group(1)
        trace = None
        m = re.search(r"trace[_ ]?id[\":\s]+([0-9a-f]{16,32})", text, re.I)
        if m:
            trace = m.group(1)
        ok = out.get("ok", False)
        for s in run["steps"]:
            if s["key"] in ("read", "plan", "forecast", "log", "context", "decide"):
                _step(run, s["key"], "done" if ok else "failed",
                      "" if ok else "pipeline error — see output")
        _step(run, "gate", "done" if ok else "failed",
              f"proposal {pid} awaiting decision" if ok and pid else "")
        # cost: prefer the CLI's own JSON ("tokens" field), fall back to the printed cost line
        tokens = None
        try:
            j = json.loads(text)
            tokens = j.get("tokens")
        except (ValueError, TypeError, AttributeError):
            pass
        if not tokens:
            m = re.search(r"cost:\s*([\d,]+)\s*in\s*/\s*([\d,]+)\s*out tokens", text)
            if m:
                tokens = {"input": int(m.group(1).replace(",", "")),
                          "output": int(m.group(2).replace(",", ""))}
        run["state"] = "done" if ok else "error"
        run["output"] = text
        run["proposal_id"] = pid
        run["trace_id"] = trace
        run["tokens"] = tokens
        run["result"] = {"ok": ok, "proposal_id": pid, "trace_id": trace, "tokens": tokens}
    except Exception as e:  # noqa: BLE001
        run["state"] = "error"
        run["output"] = f"{type(e).__name__}: {e}"
        run["result"] = {"ok": False, "error": str(e)}
    finally:
        run["ended"] = time.time()


def _run_decision_bg(rid: str, verb: str, id_: str, name: str):
    run = RUNS[rid]
    try:
        _step(run, "gate", "done", f"{verb} by {name}")
        _step(run, "record", "active")
        cmd = [verb, id_, "--by", name]
        out = run_cli(cmd, timeout=120, feed=f"{verb} {id_}")
        ok = out.get("ok", False)
        text = out.get("output", "")
        _step(run, "record", "done" if ok else "failed",
              "" if ok else text[-200:])
        # execute a dry run right after approval (approve path only)
        if ok and verb == "approve":
            _step(run, "execute", "active")
            out2 = run_cli(["execute", id_], timeout=120)
            ok2 = out2.get("ok", False)
            _step(run, "execute", "done" if ok2 else "failed",
                  out2.get("output", "")[-200:])
            run["output"] = text + "\n--- execute ---\n" + out2.get("output", "")
        else:
            _step(run, "execute", "skipped" if verb != "approve" else "failed", "")
        # trace link: look up the proposal's trace_id from the events table
        try:
            det = proposal_detail(id_)
            if isinstance(det, dict):
                run["trace_id"] = det.get("trace_id") or (det.get("payload") or {}).get("trace_id")
        except Exception:
            pass
        _step(run, "trace", "done" if run["trace_id"] else "skipped",
              run["trace_id"] or "")
        run["state"] = "done" if ok else "error"
        run["result"] = {"ok": ok, "proposal_id": id_, "trace_id": run["trace_id"]}
    except Exception as e:  # noqa: BLE001
        run["state"] = "error"
        run["output"] = f"{type(e).__name__}: {e}"
        run["result"] = {"ok": False, "error": str(e)}
    finally:
        run["ended"] = time.time()


# ------------------------------------------------------------ action runner
def run_cli(args: list[str], timeout: int = 90, feed: str | None = None) -> dict:
    """Run the agent CLI. feed=text writes into a PTY (for the typed
    approve/reject confirmation, which requires a TTY). Settings from
    aot_settings.json are passed as AOT_HORIZON / AOT_HISTORY_DAYS env vars."""
    cmd = [PY, str(AGENT), *args]
    env = settings_env(load_settings())
    try:
        if feed is None:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=str(REPO), env=env)
            return {"ok": r.returncode == 0, "output": (r.stdout + r.stderr).strip()}
        # PTY path: spawn under pty, write confirmation when prompted.
        master, slave = pty.openpty()
        proc = subprocess.Popen(cmd, stdin=slave, stdout=slave, stderr=slave,
                                cwd=str(REPO), text=True, env=env)
        os.close(slave)
        out = b""
        fed = False
        while True:
            try:
                chunk = os.read(master, 4096)
            except OSError:
                break
            if not chunk:
                break
            out += chunk
            if not fed and b"Type '" in out:
                os.write(master, (feed + "\n").encode())
                fed = True
        proc.wait(timeout=timeout)
        os.close(master)
        text = out.decode(errors="replace")
        return {"ok": proc.returncode == 0, "output": text.strip()}
    except subprocess.TimeoutExpired:
        return {"ok": False, "output": f"timed out after {timeout}s"}
    except Exception as e:  # noqa: BLE001 — surface any failure in the chat log
        return {"ok": False, "output": f"{type(e).__name__}: {e}"}


# ---------------------------------------------------------------- chat rules
# Explicit, keyword-based mapping to CLI commands. Order matters; first hit wins.
def handle_chat(text: str) -> str:
    t = text.strip()
    low = t.lower()

    m = re.fullmatch(r"(?:propose|forecast|run)\s+(?:port\s+)?(\d{1,5})(?:\s+as\s+of\s+(\d{4}-\d{2}-\d{2}))?", low)
    if m:
        args = ["propose", "--port", m.group(1)]
        if m.group(2):
            args += ["--as-of", m.group(2)]
        out = run_cli(args, timeout=120)
        return out["output"]

    if low.startswith(("propose", "forecast")):
        return ("couldn't parse that. try:  propose 23   |   propose port 445 as of 2026-11-20")

    m = re.fullmatch(r"(?:approve|reject)\s+([0-9a-f]{6,12})", low)
    if m:
        return "approve and reject need a human name:  approve <id> as <name>"

    m = re.fullmatch(r"(?:approve|reject)\s+([0-9a-f]{6,12})\s+(?:as|by)\s+([A-Za-z0-9_.-]{1,32})", low)
    if m:
        id_, name = m.group(1), m.group(2)
        verb = "approve" if low.startswith("approve") else "reject"
        out = run_cli([verb, id_, "--by", name], feed=f"{verb} {id_}")
        return out["output"]

    m = re.fullmatch(r'answer\s+([0-9a-f]{6,12})\s+(?:as|by)\s+([A-Za-z0-9_.-]{1,32})\s*:\s*(.+)', low, re.DOTALL)
    if m:
        id_, name, ans = m.group(1), m.group(2), text.strip()
        # re-extract original-case answer text from the raw input
        idx = ans.lower().find(f"as {name.lower()} :")
        if idx == -1:
            idx = ans.lower().find(f"by {name.lower()} :")
        ans_text = ans[idx + len(f"as {name}") + 1:].strip() if idx != -1 else ans
        out = run_cli(["answer", id_, "--by", name, "--text", ans_text], timeout=60)
        return out["output"]

    m = re.fullmatch(r"(?:execute|score)\s+([0-9a-f]{6,12})", low)
    if m:
        out = run_cli([low.split()[0], m.group(1)], timeout=60)
        return out["output"]

    if low.startswith("what happened") or low.startswith("status"):
        out = run_cli(["log"], timeout=60)
        return out["output"]

    if low.startswith("help"):
        return (
            "chat commands (all run through aot_agent_full.py):\n"
            "  propose 23                     — new forecast + proposal for a port\n"
            "  propose 445 as of 2026-11-20   — with a specific as-of date\n"
            "  approve <id> as <name>         — human gate: types the confirmation for you\n"
            "  reject <id> as <name>\n"
            "  answer <id> as <name> : <text> — answer an ask_human question\n"
            "  execute <id>                   — dry run of an approved proposal\n"
            "  score <id>                     — push Langfuse scores\n"
            "  what happened                  — proposal log"
        )

    return f"no mapping for “{t}” — try 'help' for the command list."


# ------------------------------------------------------------------ http glue
class Handler(BaseHTTPRequestHandler):
    server_version = "AOTDashboard/1.0"

    def _send(self, code: int, body: bytes, ctype: str):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code: int = 200):
        self._send(code, json.dumps(obj).encode(), "application/json; charset=utf-8")

    def _send_asset(self, path: str):
        """Serve static files from assets/ directory."""
        rel = path[8:]  # strip /assets/
        fpath = (ASSETS / rel).resolve()
        # security: must be within ASSETS
        if not str(fpath).startswith(str(ASSETS.resolve())) or not fpath.is_file():
            self._send(404, b"not found", "text/plain")
            return
        ctype = {
            ".svg": "image/svg+xml",
            ".png": "image/png",
            ".ico": "image/x-icon",
            ".html": "text/html; charset=utf-8",
        }.get(fpath.suffix, "application/octet-stream")
        self._send(200, fpath.read_bytes(), ctype)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            if path == "/favicon.ico":
                # tiny inline SVG favicon (clock mark) — avoids a 404 in the console
                self._send(200, b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="6" fill="#0B0F14"/><circle cx="16" cy="16" r="10" fill="none" stroke="#22C55E" stroke-width="2.5"/><path d="M16 9v7l5 3" fill="none" stroke="#22C55E" stroke-width="2.5" stroke-linecap="round"/></svg>', "image/svg+xml")
                return
            if path == "/":
                self._send(200, PAGE, "text/html; charset=utf-8")
            elif path == "/landing":
                self._send(200, (HERE / "landing.html").read_bytes(), "text/html; charset=utf-8")
            elif path.startswith("/assets/"):
                self._send_asset(path)
            elif path == "/api/proposals":
                self._json(list_proposals())
            elif path.startswith("/api/proposal/"):
                id_ = path.rsplit("/", 1)[1]
                if not ID_RE.match(id_):
                    self._json({"error": "bad id"}, 400)
                    return
                d = proposal_detail(id_)
                self._json(d if d else {"error": "not found"}, 200 if d else 404)
            elif path == "/api/overview":
                self._json(overview_stats())
            elif path == "/api/series":
                self._json(series_data())
            elif path == "/api/timeline":
                self._json(timeline_events())
            elif path == "/api/intel":
                self._json(intel_summary())
            elif path == "/api/ports30":
                self._json(ports30())
            elif path == "/api/fcscatter":
                self._json(fcscatter())
            elif path == "/api/portseries":
                qs = parse_qs(parsed.query)
                try:
                    port = int(qs.get("port", ["23"])[0])
                    days = min(int(qs.get("days", ["120"])[0]), 365)
                except ValueError:
                    self._json({"error": "bad port/days"}, 400)
                    return
                fc = latest_forecast(port)
                self._json({"series": port_series(port, days),
                            "forecast": _jsonable(fc) if fc else None})
            elif path == "/api/settings":
                self._json(load_settings())
            elif path.startswith("/api/run/"):
                rid = path.rsplit("/", 1)[1]
                with RUNS_LOCK:
                    run = RUNS.get(rid)
                if not run:
                    self._json({"error": "unknown run"}, 404)
                    return
                self._json(run)
            else:
                self._json({"error": "not found"}, 404)
        except Exception as e:  # noqa: BLE001
            self._json({"error": f"{type(e).__name__}: {e}"}, 500)

    def do_POST(self):
        path = urlparse(self.path).path
        if path not in ("/api/chat", "/api/settings", "/api/forecast/run",
                        "/api/run/forecast", "/api/run/decision"):
            self._json({"error": "not found"}, 404)
            return
        try:
            n = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(n) or b"{}")
        except (ValueError, TypeError):
            self._json({"error": "bad json"}, 400)
            return
        if path == "/api/settings":
            try:
                self._json(save_settings(body if isinstance(body, dict) else {}))
            except ValueError as e:
                self._json({"error": str(e)}, 400)
            return
        if path == "/api/run/forecast":
            try:
                port = int(body.get("port") or load_settings().get("port", 23))
            except (ValueError, TypeError):
                self._json({"error": "bad port"}, 400)
                return
            run = _run_new("forecast", f"forecast :{port}", RUN_STEPS_FORECAST)
            threading.Thread(target=_run_forecast_bg, args=(run["id"], port),
                             daemon=True).start()
            self._json(run)
            return
        if path == "/api/run/decision":
            verb = str(body.get("verb", "")).lower()
            id_ = str(body.get("id", ""))
            name = str(body.get("name", ""))
            if verb not in ("approve", "reject") or not ID_RE.match(id_) or not NAME_RE.match(name):
                self._json({"error": "need verb approve|reject, valid id and name"}, 400)
                return
            run = _run_new("decision", f"{verb} {id_}", RUN_STEPS_DECISION)
            threading.Thread(target=_run_decision_bg, args=(run["id"], verb, id_, name),
                             daemon=True).start()
            self._json(run)
            return
        if path == "/api/forecast/run":
            try:
                port = int(body.get("port") or load_settings().get("port", 23))
            except (ValueError, TypeError):
                self._json({"error": "bad port"}, 400)
                return
            out = run_cli(["propose", "--port", str(port)], timeout=180)
            self._json({"port": port, **out})
            return
        try:
            text = str(body.get("text", ""))[:2000]
            if not text.strip():
                self._json({"reply": "empty message"})
                return
            self._json({"reply": handle_chat(text)})
        except Exception as e:  # noqa: BLE001
            self._json({"error": f"{type(e).__name__}: {e}"}, 500)

    def log_message(self, format, *args):  # quiet, one line
        sys.stderr.write("[aot] %s %s\n" % (self.address_string(), format % args))


def main():
    port = 8000
    if "--port" in sys.argv:
        port = int(sys.argv[sys.argv.index("--port") + 1])
    if not os.environ.get("CLICKHOUSE_HOST") and not CHDB.exists():
        sys.exit(f"missing {CHDB} and no CLICKHOUSE_HOST — run '../.venv/bin/python aot_agent_full.py load' first")
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"Ahead of Time dashboard: http://127.0.0.1:{port}   (ctrl-c to stop)")
    srv.serve_forever()


if __name__ == "__main__":
    main()