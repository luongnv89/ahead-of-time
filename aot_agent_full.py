"""Ahead of the Attack: forecast-then-prescribe agent for network attack waves.

ClickHouse (chDB) -> Timestral forecast -> LLM (Mistral or Claude) with mitre-mcp tools -> guardrail
(verifies every ATT&CK ID through mitre-mcp) -> pending proposal -> a human approves -> dry run.
Every run is one Langfuse trace. Replay any past date with --as-of, and score it against what
really happened (`score`, `eval`).

Setup
  pip install torch git+https://github.com/mistralai/timestral.git pandas chdb mistralai anthropic langfuse mcp mitre-mcp
  mitre-mcp --http --port 8000          # in another terminal (first run downloads ATT&CK data)

Commands
  python aot_agent.py load                                  # datasets/*.csv -> ClickHouse
  python aot_agent.py propose --port 23 [--as-of 2026-09-08] [--offline] [--llm mistral|anthropic]
  python aot_agent.py approve <id> --by Luong               # interactive: you retype the id
  python aot_agent.py reject  <id> --by Luong
  python aot_agent.py execute <id>                          # only if approved; dry run only
  python aot_agent.py score   <id>                          # needs 7 days of actuals after as-of
  python aot_agent.py eval --port 23 --from 2026-08-25 --to 2026-11-20 --every 7 [--repeat 1] [--offline] [--llm mistral|anthropic]
  python aot_agent.py log

Env (read from a .env file next to this script or in the current directory; shell vars win)
  LLM_PROVIDER (mistral|anthropic; default: whichever key is set, Mistral first; --llm overrides)
  MISTRAL_API_KEY, MISTRAL_MODEL (default mistral-large-4)
  ANTHROPIC_API_KEY, ANTHROPIC_MODEL (default claude-opus-5-5), ANTHROPIC_EFFORT (default high)
  LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY, LANGFUSE_HOST or LANGFUSE_BASE_URL (https://cloud.langfuse.com for EU)
  MITRE_MCP_URL (default http://localhost:8000/mcp)
  TIMESTRAL_MODEL (default mistralai/Timestral-123M)
  --offline: no LLM call (a fixed rule decides), but mitre-mcp, Timestral, ClickHouse and
             Langfuse are all real. Use it to test the plumbing.

Data: SANS Internet Storm Center (DShield), CC BY-NC-SA 4.0.
"""
import argparse
import asyncio
import contextlib
import json
import os
import re
import sys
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
PORTS = {22: "SSH", 23: "Telnet", 445: "SMB", 3389: "RDP"}
H = 7
ACTIONS = ["no_change", "raise_alert_level", "rate_limit_service", "geo_or_asn_block_review", "investigate"]
ESCALATING = set(ACTIONS) - {"no_change"}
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

SYSTEM = f"""You are a SOC assistant for internet-facing services.
Input: for one service, the last 7 days of attack reports (DShield sensors) and a 7-day forecast
(median, p10, p90 per day). p90 is the 'plan for a bad day' level.
Task:
1. Decide ONE action from {ACTIONS}.
   Escalate (any action other than no_change) only if the forecast p90 peak or the most recent
   actual day is more than {ELEVATED}x last_7_average (the input gives p90_peak_vs_last_7_average
   and latest_actual_vs_last_7_average). Otherwise answer no_change: most weeks are normal, and a
   false alarm costs analyst time. The forecast band covers the NEXT 7 days, so do not compare the
   past actuals against it.
2. Use the mitre-mcp tools to identify 1-3 ATT&CK techniques that match this activity on this
   service, and check each ID with get_technique_by_id. Never cite an ID you did not check.
3. Answer with JSON only, no prose:
   {{"action": str, "reason": str (one sentence citing at least one forecast or actual number),
     "techniques": [ATT&CK IDs], "mitigations": [ATT&CK mitigation names, optional],
     "confidence": "low"|"medium"|"high"}}
You cannot execute anything: a human approves or rejects your proposal."""

# Offline stand-in for the LLM decision (the ATT&CK lookups still go through mitre-mcp).
OFFLINE_TECHNIQUES = {22: ["T1110", "T1021.004"], 23: ["T1595.001", "T1110"], 445: ["T1021.002", "T1210"], 3389: ["T1021.001", "T1110"]}


# ---------------- ClickHouse ----------------
def db():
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
    for p in PORTS:
        path = os.path.abspath(f"datasets/isc_port_{p}.csv")
        s.query(f"""INSERT INTO aot.attacks SELECT {p}, toDate(date), records, targets, sources
                    FROM file('{path}', CSVWithNames)""")
    s.query("OPTIMIZE TABLE aot.attacks FINAL")
    print(s.query("SELECT port, count() AS days, min(date) AS first, max(date) AS last FROM aot.attacks GROUP BY port ORDER BY port", "PrettyCompactMonoBlock"))


# ---------------- Timestral ----------------
_MODEL = None


def forecast(port, as_of):
    """Forecast the 7 days starting at as_of, using only data before as_of (and before today:
    the newest day can be incomplete)."""
    global _MODEL
    from timestral import TimestralForecaster
    data = rows(f"SELECT date, records FROM aot.attacks WHERE port = {port} AND date < '{as_of}' AND date < today() ORDER BY date")
    if len(data) < 60:
        sys.exit(f"not enough history before {as_of}")
    y = np.array([float(r["records"]) for r in data])
    name = os.environ.get("TIMESTRAL_MODEL", "mistralai/Timestral-123M")
    if _MODEL is None:
        _MODEL = TimestralForecaster.from_pretrained(name)
    fc = _MODEL.forecast(y, prediction_length=H)
    med, lo, hi = (np.asarray(x).reshape(-1)[:H] for x in (fc.median, fc.quantile(0.1), fc.quantile(0.9)))
    start = date.fromisoformat(as_of)
    avg = float(np.mean(y[-7:]))
    return {
        "service": f"{PORTS[port]} (port {port})", "model": name, "as_of": as_of,
        "last_7_actual": [{"date": r["date"], "reports": int(r["records"])} for r in data[-7:]],
        "last_7_average": int(avg),
        "p90_peak_vs_last_7_average": round(float(np.max(hi)) / avg, 2),
        "latest_actual_vs_last_7_average": round(y[-1] / avg, 2),
        "forecast_next_7": [{"date": str(start + timedelta(days=i)), "median": int(m), "p10": int(a), "p90": int(b)}
                            for i, (m, a, b) in enumerate(zip(med, lo, hi))],
    }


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


# ---------------- the agent ----------------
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


async def decide_mistral(lf, s, fc, model):
    from mistralai.client import Mistral
    client = Mistral(api_key=os.environ["MISTRAL_API_KEY"])
    tools = [{"type": "function", "function": {"name": n, **spec}} for n, spec in AGENT_TOOLS.items()]
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": json.dumps(fc)}]
    for step in range(6):
        with obs(lf, name=f"mistral-{step}", as_type="generation", model=model, input=messages) as g:
            res = client.chat.complete(model=model, messages=messages, tools=tools, tool_choice="auto", temperature=0.2)
            msg = res.choices[0].message
            g.update(output=msg.model_dump() if hasattr(msg, "model_dump") else str(msg),
                     usage_details={"input": res.usage.prompt_tokens, "output": res.usage.completion_tokens})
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


async def decide_anthropic(lf, s, fc, model):
    import anthropic
    client = anthropic.Anthropic()   # ANTHROPIC_API_KEY, or an `ant auth login` profile
    tools = [{"name": n, "description": spec["description"], "input_schema": spec["parameters"]} for n, spec in AGENT_TOOLS.items()]
    extra = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"} if model in ANTHROPIC_FALLBACK_MODELS else {}
    messages = [{"role": "user", "content": json.dumps(fc)}]
    for step in range(6):
        with obs(lf, name=f"claude-{step}", as_type="generation", model=model, input=messages) as g:
            res = client.beta.messages.create(
                model=model, max_tokens=16000, system=SYSTEM, messages=messages, tools=tools,
                output_config={"effort": os.environ.get("ANTHROPIC_EFFORT", "high")}, **extra)
            g.update(output=res.model_dump(), usage_details={"input": res.usage.input_tokens, "output": res.usage.output_tokens})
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


async def decide_llm(lf, s, fc, llm):
    provider, model = llm
    return await (decide_anthropic if provider == "anthropic" else decide_mistral)(lf, s, fc, model)


def decide_offline(fc, port):
    """Fixed rule, for testing without a Mistral key: escalate if the forecast peak (p90) is
    more than 1.5x last week's average."""
    peak = max(d["p90"] for d in fc["forecast_next_7"])
    avg = fc["last_7_average"]
    up = peak > 1.5 * avg
    return {"action": "raise_alert_level" if up else "no_change",
            "reason": f"[offline rule] forecast p90 peak {peak:,} vs last-7-day average {avg:,}",
            "techniques": OFFLINE_TECHNIQUES[port], "mitigations": [], "confidence": "low"}


async def guardrail(lf, s, p):
    """Deterministic checks. Every ATT&CK ID is re-checked through mitre-mcp."""
    errors, verified = [], {}
    with obs(lf, name="guardrail", as_type="guardrail", input=p) as gr:
        if p.get("action") not in ACTIONS:
            errors.append(f"unknown action {p.get('action')!r}")
        if not re.search(r"\d", str(p.get("reason", ""))):
            errors.append("reason cites no number")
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
    llm_name = "offline-rule" if offline else "/".join(llm)
    async with mitre_session() as s:
        with obs(lf, name="ahead-of-the-attack", as_type="agent", input={"port": port, "as_of": as_of, "kind": kind, "llm": llm_name}) as root:
            with obs(lf, name="clickhouse+timestral", as_type="tool", input={"port": port, "as_of": as_of, "horizon": H}) as t:
                fc = forecast(port, as_of)
                t.update(output=fc)
            if offline:
                proposal = decide_offline(fc, port)
            else:
                try:
                    proposal = await decide_llm(lf, s, fc, llm)
                except (json.JSONDecodeError, RuntimeError) as e:
                    proposal = {"action": None, "reason": f"agent error: {e}", "techniques": []}
            errors, verified = await guardrail(lf, s, proposal)
            trace_id = lf.get_current_trace_id() if lf else None
            root.update(output={"id": pid, "proposal": proposal, "errors": errors, "verified": verified})
    st = "invalid" if errors else ("eval" if kind == "eval" else "pending")
    log_event(pid, st, "agent", {"port": port, "as_of": as_of, "proposal": proposal, "errors": errors,
                                 "verified": verified, "forecast": fc, "trace_id": trace_id, "offline": offline, "llm": llm_name})
    return {"id": pid, "status": st, "llm": llm_name, "proposal": proposal, "errors": errors, "verified": verified, "trace_id": trace_id}


def cmd_propose(a):
    lf = tracer()
    llm = None if a.offline else llm_choice(a.llm)
    out = asyncio.run(run_once(lf, a.port, a.as_of or str(date.today()), a.offline, "live", llm))
    if lf:
        lf.flush()
    print(json.dumps(out, indent=2))


# ---------------- human gate ----------------
def cmd_decide(a, decision):
    st = status(a.id)
    if st != "pending":
        sys.exit(f"refused: proposal {a.id} is {st!r}, not pending")
    if not sys.stdin.isatty():
        sys.exit("refused: a human decides from an interactive terminal")
    p = proposal_payload(a.id)
    print(json.dumps({"as_of": p["as_of"], "port": p["port"], **p["proposal"], "verified": p["verified"]}, indent=2))
    verb = {"approved": "approve", "rejected": "reject"}[decision]
    typed = input(f"Type '{verb} {a.id}' to confirm: ").strip()
    if typed != f"{verb} {a.id}":
        sys.exit("not confirmed: nothing recorded")
    log_event(a.id, decision, f"human:{a.by}", {})
    print(f"{a.id}: {decision} by {a.by}")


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


def cmd_eval(a):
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
    print(db().query("SELECT id, ts, event, actor FROM aot.events ORDER BY ts", "PrettyCompactMonoBlock"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Ahead of the Attack")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("load")
    p = sub.add_parser("propose")
    p.add_argument("--port", type=int, default=23, choices=PORTS)
    p.add_argument("--as-of", help="replay a past date, YYYY-MM-DD (default: today)")
    p.add_argument("--offline", action="store_true")
    p.add_argument("--llm", choices=["mistral", "anthropic"], help="default: LLM_PROVIDER, else whichever API key is set")
    for d in ("approve", "reject"):
        x = sub.add_parser(d); x.add_argument("id"); x.add_argument("--by", required=True)
    sub.add_parser("execute").add_argument("id")
    sub.add_parser("score").add_argument("id")
    e = sub.add_parser("eval")
    e.add_argument("--port", type=int, default=23, choices=PORTS)
    e.add_argument("--from", dest="date_from", required=True)
    e.add_argument("--to", dest="date_to", required=True)
    e.add_argument("--every", type=int, default=7)
    e.add_argument("--repeat", type=int, default=1)
    e.add_argument("--offline", action="store_true")
    e.add_argument("--llm", choices=["mistral", "anthropic"], help="default: LLM_PROVIDER, else whichever API key is set")
    sub.add_parser("log")
    a = ap.parse_args()
    {"load": cmd_load, "propose": cmd_propose, "execute": cmd_execute, "score": cmd_score, "eval": cmd_eval, "log": cmd_log,
     "approve": lambda a: cmd_decide(a, "approved"), "reject": lambda a: cmd_decide(a, "rejected")}[a.cmd](a)
