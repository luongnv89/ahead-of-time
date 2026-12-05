#!/usr/bin/env bash
# Fetch SANS ISC porthistory for a list of ports into datasets/isc_port_<port>.csv
# Usage: scripts/fetch_isc.sh [port ...]   (default: the 20-port list below)
# Rate-limit polite: User-Agent with contact, 2s sleep between ports, retries on 429.
set -euo pipefail
cd "$(dirname "$0")/.."
UA="ahead-of-time-hackathon/0.1 (contact: luongnv89@users.noreply.github.com)"
PORTS="${*:-21 23 25 53 80 110 111 135 137 139 143 443 445 1433 3306 3389 5432 5900 8080 27017}"
END="${END:-$(date -u +%F)}"
START="${START:-2023-01-01}"

fetch_port() {
  local p=$1 out="datasets/isc_port_${p}.csv" attempt
  for attempt in 1 2 3; do
    curl -sS -m 120 -A "$UA" \
      "https://isc.sans.edu/api/porthistory/${p}/${START}/${END}?json" -o "/tmp/isc_${p}.json" \
      && python3 - "$p" <<'PY' && return 0
import csv, json, sys
p = sys.argv[1]
data = json.load(open(f"/tmp/isc_{p}.json"))
rows = [data[k] for k in sorted(data, key=int) if isinstance(data[k], dict) and data[k].get("date")]
with open(f"datasets/isc_port_{p}.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["date", "records", "targets", "sources", "tcp_pct"])
    for r in rows:
        w.writerow([r["date"], r["records"], r["targets"], r["sources"],
                    round(100.0 * int(r.get("tcp") or 0) / max(1, int(r.get("records") or 1)), 1)])
print(f"port {p}: {len(rows)} rows")
PY
    echo "port $p: attempt $attempt failed, retrying in 60s" >&2
    sleep 60
  done
  echo "port $p: FAILED after 3 attempts" >&2
  return 1
}

for p in $PORTS; do
  fetch_port "$p" || true
  sleep 2
done
echo "done: $(ls datasets/isc_port_*.csv | wc -l | tr -d ' ') port files"