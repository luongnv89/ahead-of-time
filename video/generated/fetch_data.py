"""Pull the real figures the demo video shows (read-only): ClickHouse Cloud + Langfuse.
Writes video/generated/data.json. No secrets are written."""
import os, json, base64, urllib.request, urllib.parse, datetime as dt

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for line in open(os.path.join(ROOT, '.env')):
    line = line.strip()
    if line and not line.startswith('#') and '=' in line:
        k, v = line.split('=', 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

import clickhouse_connect
host = os.environ['CLICKHOUSE_HOST'].replace('https://', '').replace('http://', '').split(':')[0]
c = clickhouse_connect.get_client(host=host, port=int(os.environ.get('CLICKHOUSE_PORT', '8443')),
                                  username=os.environ.get('CLICKHOUSE_USER', 'default'),
                                  password=os.environ.get('CLICKHOUSE_PASSWORD', ''), secure=True, database='aot')

def q(sql):
    r = c.query(sql)
    return {'sql': sql, 'cols': list(r.column_names), 'rows': [[str(x) for x in row] for row in r.result_rows]}

data = {'fetched_at': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}
data['collect'] = [
    q('SELECT count(), min(date), max(date) FROM aot.attacks'),
    q('SELECT count() FROM aot.intel'),
    q('SELECT count(DISTINCT port) FROM aot.attacks'),
]
data['forecast_count'] = q('SELECT count() FROM aot.forecasts')
data['events'] = q('SELECT id, ts, event, actor FROM aot.events ORDER BY ts DESC LIMIT 10')
data['ledger'] = q('SELECT id, port, as_of, model, horizon, p90_peak, p90_peak_ratio, created_at FROM aot.forecasts ORDER BY created_at DESC LIMIT 5')

props = {}
for pid in ['d9f0f797', 'c0cd4ad4', 'd81bdcc1']:
    p = json.loads(c.query(f"SELECT payload FROM aot.events WHERE id = '{pid}' AND event = 'pending'").result_rows[0][0])
    props[pid] = {'port': p.get('port'), 'as_of': p.get('as_of'), 'proposal': p.get('proposal'),
                  'verified': p.get('verified'), 'trace_id': p.get('trace_id'), 'tokens': p.get('tokens'),
                  'forecast': {k: p.get('forecast', {}).get(k) for k in ['last_7_average', 'p90_peak_vs_last_7_average', 'latest_actual_vs_last_7_average', 'forecast_next_7']}}
data['proposals'] = props

# Langfuse spans of the d9f0f797 run (v2 observations API)
auth = base64.b64encode((os.environ['LANGFUSE_PUBLIC_KEY'] + ':' + os.environ['LANGFUSE_SECRET_KEY']).encode()).decode()
tid = props['d9f0f797']['trace_id']
url = ('https://cloud.langfuse.com/api/public/v2/observations?fields=core,basic,usage&limit=200'
       '&fromStartTime=2026-12-05T00:00:00Z&toStartTime=2026-12-06T00:00:00Z&traceId=' + tid)
req = urllib.request.Request(url, headers={'Authorization': 'Basic ' + auth})
obs = [o for o in json.load(urllib.request.urlopen(req, timeout=60))['data'] if o.get('traceId') == tid]
def ts(s): return dt.datetime.fromisoformat(s.replace('Z', '+00:00'))
spans = []
for o in obs:
    lat = (ts(o['endTime']) - ts(o['startTime'])).total_seconds() if o.get('endTime') else None
    u = o.get('usageDetails') or {}
    spans.append({'id': o['id'], 'parent': o.get('parentObservationId'), 'name': o.get('name'), 'type': o.get('type'),
                  'start': o['startTime'], 'latency_s': round(lat, 2) if lat is not None else None,
                  'tokens_in': u.get('input'), 'tokens_out': u.get('output')})
spans.sort(key=lambda s: s['start'])
data['trace'] = {'trace_id': tid, 'spans': spans}
json.dump(data, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data.json'), 'w'), indent=1)
print('ok', len(spans), 'spans', data['fetched_at'])
