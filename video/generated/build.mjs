// Generates the Ahead of Time demo video (draft): real captures + rendered data panels + TTS scratch voice.
// Usage: node video/generated/build.mjs [--only S1,S8] [--rate 185] [--voice Samantha] [--skip-capture]
// Needs: Google Chrome, ffmpeg/ffprobe, macOS say, dashboard at http://127.0.0.1:8765, data.json (fetch_data.py).
import { spawn, execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '..', '..');
const args = process.argv.slice(2);
const opt = (k, d) => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : d; };
const ONLY = opt('--only', '') ? opt('--only').split(',') : null;
const RATE = opt('--rate', '182');
const VOICE = opt('--voice', 'Samantha');
const SKIP_CAPTURE = args.includes('--skip-capture');
const CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const DASH = 'http://127.0.0.1:8765/';
const D = JSON.parse(fs.readFileSync(path.join(HERE, 'data.json'), 'utf8'));
const dirs = ['caps', 'frames', 'audio', 'clips'].map(d => path.join(HERE, d));
dirs.forEach(d => fs.mkdirSync(d, { recursive: true }));
const [CAPS, FRAMES, AUDIO, CLIPS] = dirs;
const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
const fmt = n => Number(n).toLocaleString('en-US');

// ---------------------------------------------------------------- Chrome via CDP
let chrome, ws, msgId = 0; const pending = new Map();
async function startChrome() {
  const prof = path.join(HERE, '.chrome-profile');
  chrome = spawn(CHROME, ['--headless=new', '--disable-gpu', '--hide-scrollbars', '--remote-debugging-port=9334',
    '--user-data-dir=' + prof, '--no-first-run', 'about:blank'], { stdio: 'ignore' });
  for (let i = 0; i < 50; i++) {
    try { const t = await (await fetch('http://127.0.0.1:9334/json/list')).json();
      const page = t.find(x => x.type === 'page'); if (page) { ws = new WebSocket(page.webSocketDebuggerUrl); break; } } catch {}
    await new Promise(r => setTimeout(r, 200));
  }
  await new Promise(r => ws.addEventListener('open', r, { once: true }));
  ws.addEventListener('message', e => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } });
  await cdp('Page.enable');
}
const cdp = (method, params = {}) => new Promise((res, rej) => { const id = ++msgId;
  pending.set(id, m => m.error ? rej(new Error(method + ': ' + m.error.message)) : res(m.result)); ws.send(JSON.stringify({ id, method, params })); });
const sleep = ms => new Promise(r => setTimeout(r, ms));
async function shot(url, out, { w = 1920, h = 1080, wait = 1500, js = null } = {}) {
  await cdp('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: 1, mobile: false });
  await cdp('Page.navigate', { url }); await sleep(wait);
  if (js) { await cdp('Runtime.evaluate', { expression: js, awaitPromise: true }); await sleep(1500); }
  const r = await cdp('Page.captureScreenshot', { format: 'png', clip: { x: 0, y: 0, width: w, height: h, scale: 1 } });
  fs.writeFileSync(out, Buffer.from(r.data, 'base64'));
}

// ---------------------------------------------------------------- frame template
const PHASES = ['1 Collect', '2 Forecast', '3 Prescribe', '4 Human decision', '5 Execute', '6 Learn'];
const CSS = `
*{box-sizing:border-box;margin:0;padding:0}
body{width:1920px;height:1080px;background:#000;color:#fff;font:22px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif;overflow:hidden;position:relative}
.mono{font-family:ui-monospace,"SF Mono",Menlo,monospace}
.top{position:absolute;left:0;right:0;top:0;height:76px;display:flex;align-items:center;gap:14px;padding:0 64px;border-bottom:1px solid #1F1F1F}
.brand{font:700 24px system-ui;letter-spacing:-.01em;margin-right:auto}
.brand b{color:#22C55E}
.chip{font:600 15px ui-monospace,Menlo,monospace;padding:6px 14px;border-radius:20px;border:1px solid #2E2E2E;color:#6B7280}
.chip.on{background:#22C55E;border-color:#22C55E;color:#000}
.main{position:absolute;left:64px;right:64px;top:100px;height:790px}
.cap img{width:100%;height:100%;object-fit:contain;object-position:top center;border:1px solid #2E2E2E;border-radius:10px;background:#0A0A0A}
.src{position:absolute;left:64px;top:896px;color:#6B7280;font:14px ui-monospace,Menlo,monospace}
.caption{position:absolute;left:50%;transform:translateX(-50%);bottom:34px;width:1600px;text-align:center;font:500 31px/1.35 system-ui;color:#fff;
  background:rgba(0,0,0,.82);padding:12px 28px;border-radius:10px}
.ov{position:absolute;right:96px;bottom:220px;max-width:880px;background:rgba(10,10,10,.94);border:1px solid #2E2E2E;border-left:4px solid #22C55E;
  border-radius:10px;padding:20px 26px;box-shadow:0 20px 60px rgba(0,0,0,.6)}
.ov div{font:500 20px/1.5 ui-monospace,Menlo,monospace;color:#E5E7EB}
.ov div.h{font:700 24px system-ui;color:#22C55E;margin-bottom:6px}
.panel{background:#0A0A0A;border:1px solid #1F1F1F;border-radius:12px;padding:28px 34px;height:100%}
.ph{font:600 15px ui-monospace,Menlo,monospace;color:#22C55E;text-transform:uppercase;letter-spacing:.12em;margin-bottom:6px}
h1{font:700 40px/1.2 system-ui;letter-spacing:-.01em;margin-bottom:22px}
.qb{margin-bottom:18px}
.sql{font:20px ui-monospace,Menlo,monospace;color:#9CA3AF}
.sql b{color:#22C55E;font-weight:600}
table.r{border-collapse:collapse;font:20px ui-monospace,Menlo,monospace;margin-top:6px}
table.r th{color:#6B7280;font-weight:600;text-align:left;padding:4px 22px 4px 0;border-bottom:1px solid #2E2E2E}
table.r td{color:#fff;padding:5px 22px 5px 0;border-bottom:1px solid #161616}
.term{font:21px/1.6 ui-monospace,Menlo,monospace;color:#D1D5DB;white-space:pre}
.term .p{color:#22C55E} .term .d{color:#6B7280}
.grid4{display:grid;grid-template-columns:1fr 1fr;gap:20px}
.card{border:1px solid #2E2E2E;border-radius:10px;padding:18px 22px;background:#050505}
.card h3{font:700 22px system-ui;margin-bottom:8px}
.card .k{font:20px/1.6 ui-monospace,Menlo,monospace;color:#E5E7EB}
.card .c{color:#9CA3AF;font-size:18px;margin-top:8px}
.card .g{color:#22C55E} .card .w{color:#F59E0B}
.slot{height:100%;border:3px dashed #F59E0B;border-radius:14px;display:flex;flex-direction:column;justify-content:center;padding:0 90px;background:#0A0700}
.slot .t{font:700 22px ui-monospace,Menlo,monospace;color:#F59E0B;letter-spacing:.1em;margin-bottom:14px}
.slot h1{font-size:46px}
.slot li{font:24px/1.7 system-ui;color:#E5E7EB;margin-left:28px}
`;
function frame({ phase = [], main, overlay = null, caption = '', source = '' }) {
  const chips = PHASES.map((p, i) => '<span class="chip' + (phase.includes(i + 1) ? ' on' : '') + '">' + p + '</span>').join('');
  const ov = overlay ? '<div class="ov">' + overlay.map((l, i) => '<div' + (i === 0 && l.startsWith('#') ? ' class="h"' : '') + '>' + esc(l.replace(/^#/, '')) + '</div>').join('') + '</div>' : '';
  return '<!doctype html><html><head><meta charset="utf-8"><style>' + CSS + '</style></head><body>' +
    '<div class="top"><div class="brand">Ahead <b>of</b> Time</div>' + chips + '</div>' +
    '<div class="main">' + main + '</div>' + (source ? '<div class="src">' + esc(source) + '</div>' : '') + ov +
    (caption ? '<div class="caption">' + esc(caption) + '</div>' : '') + '</body></html>';
}
const capMain = name => '<div class="cap" style="height:100%"><img src="file://' + path.join(CAPS, name + '.png') + '"></div>';
const resultTable = q => '<table class="r"><tr>' + q.cols.map(c => '<th>' + esc(c) + '</th>').join('') + '</tr>' +
  q.rows.map(r => '<tr>' + r.map(x => '<td>' + esc(x.replace(/.d{3,6}$/, '')) + '</td>').join('') + '</tr>').join('') + '</table>';
const sqlHL = s => esc(s).replace(/(SELECT|FROM|ORDER BY|DESC|LIMIT|DISTINCT|WHERE|AND)/g, '<b>$1</b>');

// ---------------------------------------------------------------- panels (real data, rendered)
function pCollect() {
  const cron = '0 6 * * *  cd ~/…/ahead-of-time && .venv/bin/python scripts/feed_clickhouse.py --propose';
  return '<div class="panel"><div class="ph">1 Collect · ClickHouse Cloud</div><h1>The data lives in ClickHouse</h1>' +
    D.collect.map(q => '<div class="qb"><div class="sql">' + sqlHL(q.sql) + ';</div>' + resultTable(q) + '</div>').join('') +
    '<div class="qb"><div class="sql">$ crontab -l</div><div class="term" style="font-size:19px">' + esc(cron) + '</div></div></div>';
}
function pWatcher() {
  const log = fs.readFileSync(path.join(ROOT, 'logs/auto_forecast.log'), 'utf8').split('
').filter(l => l.startsWith('[watch')).slice(-7);
  const cron = '*/5 * * * *  cd ~/…/ahead-of-time && .venv/bin/python scripts/auto_forecast.py once';
  return '<div class="panel"><div class="ph">2 Forecast · data-triggered watcher</div><h1>Fresh data triggers the forecast. Nothing fresh, nothing runs.</h1>' +
    '<div class="term"><span class="p">$</span> crontab -l | grep auto_forecast
' + esc(cron) + '

<span class="p">$</span> tail logs/auto_forecast.log
' +
    log.map(l => '<span class="d">' + esc(l) + '</span>').join('
') + '</div>' +
    '<div class="qb" style="margin-top:22px"><div class="sql">' + sqlHL(D.forecast_count.sql) + ';</div>' + resultTable(D.forecast_count) + '</div></div>';
}
function pArch(learn = false) {
  const col = (n, title, nodes, hl) => '<div style="flex:1;border:1px solid ' + (hl ? '#22C55E' : '#2E2E2E') + ';border-radius:12px;padding:16px;background:' + (hl ? '#04140A' : '#0A0A0A') + ';display:flex;flex-direction:column;gap:12px">' +
    '<div style="font:700 16px ui-monospace,Menlo,monospace;color:' + (hl ? '#22C55E' : '#9CA3AF') + ';letter-spacing:.08em;text-transform:uppercase">' + n + ' ' + title + '</div>' +
    nodes.map(([a, b, c]) => '<div style="border:1px solid ' + (c || '#374151') + ';border-radius:8px;padding:10px 12px;background:#000"><div style="font:600 19px system-ui">' + a + '</div><div style="font:15px/1.4 ui-monospace,Menlo,monospace;color:#9CA3AF;margin-top:4px">' + b + '</div></div>').join('<div style="text-align:center;color:#22C55E;font:700 18px monospace">↓</div>') + '</div>';
  const arrow = '<div style="align-self:center;color:#22C55E;font:700 30px monospace;padding:0 6px">→</div>';
  const cols = [
    col(1, 'Collect', [['ISC DShield API', '21 ports · daily counts'], ['feed_clickhouse.py', 'cron 06:00'], ['ClickHouse Cloud', 'aot.attacks 30,134 rows<br>aot.intel 586k IPs', '#22C55E']]),
    col(2, 'Forecast', [['auto_forecast.py', 'every 5 min · data-triggered<br>idempotent'], ['Timestral-123M', 'p10 / median / p90'], ['aot.forecasts', 'model · horizon · band · time', '#22C55E']]),
    col(3, 'Prescribe', [['Mistral Large 4 agents', 'orchestrator · forecaster<br>context · decider'], ['Guardrail', 'ATT&amp;CK IDs re-verified<br>via mitre-mcp'], ['Proposal', 'action + band, or ask_human']]),
    col(4, 'Human decision', [['Human gate', 'typed approve · reject<br>· answer', '#F59E0B'], ['aot.events', 'append-only audit', '#22C55E']]),
    col(5, 'Execute', [['Execute', 'dry run only', '#3B82F6']]),
    col(6, 'Learn', learn ? [['Score after a week', 'action_justified<br>band_coverage'], ['FUTURE WORK', 'gap(real event, forecast)<br>× operator decision<br>→ tune model + thresholds', '#F59E0B']] : [['Score after a week', 'action_justified<br>band_coverage']], learn),
  ];
  const bar = learn
    ? '<div style="margin-top:16px;border:2px dashed #F59E0B;border-radius:10px;padding:12px 18px;font:600 20px ui-monospace,Menlo,monospace;color:#F59E0B">⟲ FUTURE WORK, not built: feedback loop from 6 Learn back to 2 Forecast and 3 Prescribe · the score step and aot.events already capture the inputs</div>'
    : '<div style="margin-top:16px;border:1px solid #3B82F6;border-radius:10px;padding:12px 18px;font:600 20px ui-monospace,Menlo,monospace;color:#93C5FD">Langfuse · one trace per agent run (phases 2–3): every agent span, every mitre-mcp lookup, tokens per run</div>';
  return '<div class="panel" style="display:flex;flex-direction:column"><div class="ph">' + (learn ? '6 Learn · future work' : 'The whole pipeline') + '</div>' +
    '<div style="display:flex;gap:0;flex:1;align-items:stretch">' + cols.join(arrow) + '</div>' + bar + '</div>';
}
function pTrace() {
  const sp = D.trace.spans, t0 = Date.parse(sp[0].start), total = sp[0].latency_s;
  const depth = s => s.parent ? (sp.find(x => x.id === s.parent)?.parent ? 2 : 1) : 0;
  const color = { AGENT: '#22C55E', GENERATION: '#38BDF8', TOOL: '#F59E0B', GUARDRAIL: '#A78BFA' };
  const rows = sp.map(s => { const off = (Date.parse(s.start) - t0) / 1000, w = Math.max(0.35, (s.latency_s / total) * 100);
    return '<div style="display:grid;grid-template-columns:520px 1fr 210px;gap:16px;align-items:center;height:41px;border-bottom:1px solid #161616">' +
      '<div style="padding-left:' + depth(s) * 26 + 'px;font:19px ui-monospace,Menlo,monospace;white-space:nowrap"><span style="color:' + color[s.type] + ';font-size:14px;margin-right:10px">' + s.type + '</span>' + esc(s.name) + '</div>' +
      '<div style="position:relative;height:16px;background:#111;border-radius:4px"><div style="position:absolute;top:0;bottom:0;left:' + (off / total * 100).toFixed(2) + '%;width:' + w.toFixed(2) + '%;background:' + color[s.type] + ';border-radius:4px;opacity:.85"></div></div>' +
      '<div style="font:18px ui-monospace,Menlo,monospace;color:#D1D5DB;text-align:right">' + s.latency_s.toFixed(2) + ' s' + (s.tokens_in ? '<span style="color:#9CA3AF"> · ' + fmt(s.tokens_in) + '/' + fmt(s.tokens_out) + '</span>' : '') + '</div></div>'; }).join('');
  return '<div class="panel" style="padding-top:22px"><div class="ph">Langfuse · trace of proposal d9f0f797 · port 445</div><h1 style="font-size:34px;margin-bottom:12px">One trace per run: every agent, every lookup, timed</h1>' + rows + '</div>';
}
function pCards() {
  return '<div class="panel"><div class="ph">6 Learn · measured, including the misses</div><h1>What the backtests say</h1><div class="grid4">' +
    '<div class="card"><h3>Holdout · 30 unseen days, port 23</h3><div class="k">MAE <span class="g">346,855</span> reports/day<br>MAPE <span class="g">35.4%</span> · band coverage <span class="w">77%</span> (target 80%)</div><div class="c">15 Nov wave (3.75M in a day) under-forecast: MAPE 46–53% that week</div></div>' +
    '<div class="card"><h3>History window (7-day horizon, MAE)</h3><div class="k">7d 587,316 · 30d 456,511<br>90d 405,596 · full <span class="g">397,003</span><br>naive <span class="w">573,830</span></div><div class="c">full history best; a 7-day history loses to naive</div></div>' +
    '<div class="card"><h3>Horizon (full history, MAE / MAPE)</h3><div class="k">1d 281,668 / 30.5%<br>3d 353,123 / 35.9%<br>7d 397,003 / 36.3%</div><div class="c">most skill in day 1; error plateaus by day 2 → 3-day default</div></div>' +
    '<div class="card"><h3>Model size</h3><div class="k">209M vs 123M: ≤0.6% MAE<br>5M vs 123M: within 2.1% MAE<br>bands: 209M 80% · 123M 76%</div><div class="c">keep 123M; larger is one env var away (TIMESTRAL_MODEL)</div></div>' +
    '</div><div class="src" style="position:static;margin-top:16px">Timestral-123M · as-of 2026-10-30 → 2026-11-28 · benchmarks/holdout-report.md, model-size-benchmark.md, model-size-small-report.md</div></div>';
}
function pEvents() {
  return '<div class="panel"><div class="ph">5 Execute · the audit log</div><h1>Every decision is an append-only event</h1>' +
    '<div class="qb"><div class="sql">' + sqlHL(D.events.sql) + ';</div>' + resultTable(D.events) + '</div></div>';
}
const pSlot = (seg, title, beats, dur) => '<div class="slot"><div class="t">LIVE CLIP SLOT · ' + seg + ' · ' + dur.toFixed(1) + ' s</div><h1>' + title + '</h1><ul>' +
  beats.map(b => '<li>' + b + '</li>').join('') + '</ul><div style="margin-top:22px;color:#9CA3AF;font:20px ui-monospace,Menlo,monospace">Record per video/RECORDING_CHECKLIST.md, then drop the clip into clips/' + seg + '.mov and re-run build.mjs</div></div>';

// ---------------------------------------------------------------- the 13 segments (narration corrected against data)
const P = D.proposals;
const SEGMENTS = [
  { id: 'S1', phase: [], cap: 'dash_overview', source: 'operator dashboard · live', overlay: ['#Ahead of Time', 'forecast → prescription → human gate'],
    vo: ['This system forecasts the next internet attack wave, then tells a human operator exactly what to do.'] },
  { id: 'S2', phase: [], cap: 'dash_fvr', source: 'operator dashboard · live', overlay: ['#Public data tells you yesterday.', 'You need tomorrow, and a decision.'],
    vo: ['Operators watch DShield scanning rise, but the public data lags.', 'Nobody asks the question that matters: what comes next week, and what should I do about it?'] },
  { id: 'S3', phase: [1], panel: pCollect, source: 'query results · ClickHouse Cloud · ' + D.fetched_at,
    vo: ['SANS ISC feeds twenty-one ports, every day, into ClickHouse Cloud.', 'Thirty thousand daily rows since 2023, plus 586 thousand labeled DShield IPs.', 'A cron job refetches every morning at six. The data lives in ClickHouse, and SQL does the aggregation.'] },
  { id: 'S4', phase: [2], panel: pWatcher, source: 'logs/auto_forecast.log · crontab · ClickHouse Cloud · ' + D.fetched_at,
    overlay: ['#auto_forecast.py', 'cron */5 · data-triggered · idempotent', 'verified: 20/20 fresh ports in 75 s', 'second run: no-op'],
    vo: ['A five-minute watcher compares the newest attack day against the forecast ledger.', 'Fresh data in ClickHouse triggers Timestral, only for ports that are actually fresh.', "It's idempotent: twenty ports forecast in 75 seconds, and a second run does nothing."] },
  { id: 'S5', phase: [1, 2, 3, 4, 5, 6], panel: () => pArch(false), source: 'architecture · as built 2026-12-05',
    vo: ['Here is the whole pipeline.', 'Fresh ISC data lands in ClickHouse Cloud, and a watcher triggers Timestral to forecast.', 'Mistral Large 4 agents turn the forecast and ATT&CK context into a prescription.', 'A human decides, execution is a dry run, and Langfuse traces every agent run.'] },
  { id: 'S6', phase: [2, 3], slot: ['Guided run on port 445', ['Dashboard → Guided run → port 445 → ▶ Run forecast', 'Steps light up: read → plan → forecast → log → context → decide → gate', 'Wait for the result, the token line and the Langfuse trace link', 'Real run only; time-lapse ×2 in edit is fine']],
    vo: ['The operator clicks Run forecast for port 445, SMB.', 'Watch the pipeline: history read from ClickHouse, the orchestrator planning, Timestral forecasting, the result logged, the context agent pulling ATT&CK techniques, and the decider prescribing.', 'And it stops at a human gate. That stop is the product.'] },
  { id: 'S7', phase: [2, 3], panel: pTrace, source: 'rendered from the Langfuse observations API · trace ' + D.trace.trace_id.slice(0, 8) + '… · 2026-12-05',
    vo: ['Every step is traced in Langfuse: the orchestrator, the forecaster, the context agent, two decider calls, the guardrail, and each MITRE lookup.', 'This run took 68 seconds and used about 3.8 thousand input and 5 thousand output tokens.', 'Once a week of actuals exists, the score step computes whether the action was justified, and how much of the band held.'] },
  { id: 'S8', phase: [3], cap: 'dash_prop_445', source: 'operator dashboard · Proposals · live',
    overlay: ['#d9f0f797 · port 445 · raise_alert_level', 'p90 42,139 on 2026-12-07 = 1.56× avg 27,047', 'threshold 1.25× · confidence: medium', 'T1046 · T1190 · T1110 re-verified via mitre-mcp'],
    vo: ['This is a live proposal from today: raise the alert level on port 445.', 'The p90 peak hits 42 thousand on December seventh, one and a half times the weekly average, past the escalation threshold.', 'Techniques: network service discovery, exploit of public-facing applications, and brute force, each re-verified through the MITRE MCP server.',
      { text: "And when signals disagree, the decider doesn't guess. It stops and asks, like this live question on port 21.", cap: 'dash_prop_21', overlay: ['#c0cd4ad4 · port 21 · ask_human', 'p90 1.37× avg, but latest day 0.73×', 'the decider stops and asks the operator'] }] },
  { id: 'S9', phase: [6], panel: pCards, source: '',
    vo: ["We're honest about what works.", "On thirty unseen days, the forecast's mean error is 35 percent, and its band covers 77 percent of days against an 80 percent target.", 'More history helps up to about ninety days, and full history is slightly better still. A seven-day history loses to the naive baseline.', 'Most of the skill is in the first day or two, which is why the horizon is three days.', 'And a bigger model was barely better, so we kept the 123-million-parameter one.'] },
  { id: 'S10', phase: [4], slot: ['Approve at the human gate', ['Dashboard → Proposals → d9f0f797', 'Type the operator name → Approve', 'Steps: gate → record (CLI typed confirmation) → dry-run execute', 'A human clicks this, on camera']],
    vo: ['The human gate. The operator types their name and approves.', "The decision is recorded through the command line's typed confirmation, never written by the server, and it lands in the audit log."] },
  { id: 'S11', phase: [5], panel: pEvents, source: 'query results · ClickHouse Cloud · ' + D.fetched_at,
    overlay: ['#execute = dry run only', 'score → action_justified · band_coverage'],
    vo: ['Execution is a dry run: nothing touches the real world unsupervised.', 'Every event is in the audit table, and once real data arrives, the score step checks whether the action was justified.'] },
  { id: 'S12', phase: [6], panel: () => pArch(true), source: 'future work · not built',
    vo: ['Next: close the loop.', 'Every event gives us the gap between the prediction and the real attack.', "Combined with the operator's decision, that becomes feedback that tunes the model and the decision thresholds.", "The score step and the audit log already capture what's needed. This part is future work."] },
  { id: 'S13', phase: [], cap: 'landing', source: 'luongnv.com/ahead-of-time',
    overlay: ['#luongnv.com/ahead-of-time', 'github.com/luongnv89/ahead-of-time · Apache-2.0', 'Timestral · Mistral Large 4 · ClickHouse Cloud · Langfuse'],
    vo: ['Built today at the Ahead of Time hackathon in Paris, with Mistral, ClickHouse and Langfuse.', 'Open-sourced under Apache 2.0. Thank you.'] },
];

// spoken form for TTS (captions keep the written form)
const SAY = [[/ATT&CK/g, 'attack'], [/p90/g, 'P 90'], [/DShield/g, 'D Shield'], [/ISC/g, 'I S C'], [/SMB/g, 'S M B'], [/MCP/g, 'M C P'],
  [/ClickHouse/g, 'Click House'], [/Langfuse/g, 'Lang fuse'], [/Apache 2.0/g, 'Apache two point oh'], [/123-million/g, 'hundred-twenty-three-million']];
const spoken = t => SAY.reduce((s, [a, b]) => s.replace(a, b), t);
const probe = f => parseFloat(execFileSync('ffprobe', ['-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', f]).toString());
const srtTime = s => { const ms = Math.round(s * 1000), h = Math.floor(ms / 3600000), m = Math.floor(ms % 3600000 / 60000), x = Math.floor(ms % 60000 / 1000);
  return [h, m, x].map(v => String(v).padStart(2, '0')).join(':') + ',' + String(ms % 1000).padStart(3, '0'); };

// ---------------------------------------------------------------- build
const segs = SEGMENTS.filter(s => !ONLY || ONLY.includes(s.id));
await startChrome();
try {
  if (!SKIP_CAPTURE) {
    const need = new Set(segs.flatMap(s => [s.cap, ...s.vo.map(v => v.cap)]).filter(Boolean));
    const W = { w: 1792, h: 790 };
    if (need.has('dash_overview')) await shot(DASH, path.join(CAPS, 'dash_overview.png'), { ...W, wait: 5000 });
    if (need.has('dash_fvr')) await shot(DASH, path.join(CAPS, 'dash_fvr.png'), { ...W, wait: 5000,
      js: "(()=>{const el=[...document.querySelectorAll('*')].find(e=>e.children.length<4&&/Forecast vs reality/i.test(e.textContent));if(el)el.scrollIntoView({block:'start'});})()" });
    for (const [name, pid] of [['dash_prop_445', 'd9f0f797'], ['dash_prop_21', 'c0cd4ad4']]) if (need.has(name))
      await shot(DASH, path.join(CAPS, name + '.png'), { ...W, wait: 4000,
        js: "(async()=>{showView('proposals');await loadProposals();select('" + pid + "');})()" });   // read-only: view + select, no action buttons
    if (need.has('landing')) await shot('file://' + path.join(ROOT, 'site/index.html'), path.join(CAPS, 'landing.png'), { ...W, wait: 3000 });
  }
  const list = [], srt = []; let t = 0, n = 0;
  for (const seg of segs) {
    // 1. audio per sentence
    const items = seg.vo.map((v, i) => { const it = typeof v === 'string' ? { text: v } : v;
      const a = path.join(AUDIO, seg.id + '_' + i + '.aiff');
      execFileSync('say', ['-v', VOICE, '-r', RATE, '-o', a, spoken(it.text)]);
      return { ...it, audio: a, dur: probe(a) }; });
    const segDur = items.reduce((s, it) => s + it.dur + 0.35, 0) + 0.5;
    // 2. frames + clips
    let curCap = seg.cap, curOv = seg.overlay;
    items.forEach((it, i) => {
      if (it.cap) curCap = it.cap; if (it.overlay) curOv = it.overlay;
      const main = seg.slot ? pSlot(seg.id, seg.slot[0], seg.slot[1], segDur) : seg.panel ? seg.panel() : capMain(curCap);
      const html = frame({ phase: seg.phase, main, overlay: seg.slot ? null : curOv, caption: it.text, source: seg.slot ? '' : seg.source });
      const hf = path.join(FRAMES, seg.id + '_' + i + '.html'), pf = hf.replace(/.html$/, '.png');
      fs.writeFileSync(hf, html); it.html = hf; it.png = pf;
      it.clipDur = it.dur + 0.35 + (i === items.length - 1 ? 0.5 : 0);
    });
    for (const it of items) await shot('file://' + it.html, it.png, { wait: 600 });
    for (const [i, it] of items.entries()) {
      const out = path.join(CLIPS, seg.id + '_' + i + '.mp4');
      execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-loop', '1', '-framerate', '30', '-i', it.png, '-i', it.audio,
        '-filter_complex', '[1:a]aresample=48000,apad[a]', '-map', '0:v', '-map', '[a]', '-t', it.clipDur.toFixed(3),
        '-c:v', 'libx264', '-preset', 'veryfast', '-tune', 'stillimage', '-pix_fmt', 'yuv420p', '-r', '30',
        '-c:a', 'aac', '-b:a', '160k', '-ac', '2', out]);
      list.push("file '" + out + "'");
      srt.push(++n + '
' + srtTime(t) + ' --> ' + srtTime(t + it.dur + 0.2) + '
' + it.text + '
');
      t += it.clipDur;
    }
    console.log(seg.id, segDur.toFixed(1) + 's');
  }
  const tag = ONLY ? '-pilot' : '';
  fs.writeFileSync(path.join(HERE, 'concat.txt'), list.join('
') + '
');
  fs.writeFileSync(path.join(HERE, 'demo' + tag + '.srt'), srt.join('
'));
  const raw = path.join(HERE, 'raw' + tag + '.mp4'), out = path.join(HERE, 'ahead-of-time-demo' + tag + '.mp4');
  execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', path.join(HERE, 'concat.txt'), '-c', 'copy', raw]);
  execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-i', raw, '-i', path.join(HERE, 'demo' + tag + '.srt'), '-map', '0', '-map', '1',
    '-c', 'copy', '-c:s', 'mov_text', '-metadata:s:s:0', 'language=eng', out]);
  fs.unlinkSync(raw);
  console.log('TOTAL', t.toFixed(1) + 's', '->', out);
} finally { try { ws.close(); } catch {} chrome.kill(); }
