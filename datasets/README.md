# Datasets

Daily internet scan / attack counts per TCP port, used as the forecasting target for
this project. All five CSVs come from the **SANS Internet Storm Center (ISC) / DShield**
public API and were fetched on **2026-12-05**.

## Source & license

- **Source:** SANS ISC / DShield port-history API — `https://isc.sans.edu/api/porthistory/<port>`
- **License:** Creative Commons **BY-NC-SA 4.0** (non-commercial, share-alike). Commercial use to
  protect your own company is also permitted per the API page. **Credit "SANS Internet Storm
  Center (DShield)"** in any public use.
- Polite use: send a `User-Agent` with contact info; no strict rate limit, but the API returns
  HTTP 429 under load.

## How the data is collected

1. **DShield** is a distributed honeypot network: thousands of volunteers run low-interaction
   sensors that log unsolicited connection attempts to reserved/sensitive ports.
2. **ISC** aggregates those sensor logs and publishes **daily counts per port** through its
   public API (`porthistory`). Each day yields one row per port: how many attack reports were
   received, how many unique attacking IPs (sources) and how many unique victim IPs (targets)
   they came from/went to.
3. This repo fetched each port's full history (2023-01-01 → 2026-12-04, ~1,435 days, no gaps)
   with:
   ```bash
   curl 'https://isc.sans.edu/api/porthistory/<port>?showday=5'
   ```
   `showday=5` returns the last 5 days per request; the fetch loop walks backward day by day
   until 2023-01-01, then converts the XML into the CSVs in this folder.

## Files

| File | Port | Meaning |
|---|---|---|
| `isc_port_22.csv` | 22 | SSH scanning/brute-force |
| `isc_port_23.csv` | 23 | Telnet — classic IoT botnet probing (Mirai-style) |
| `isc_port_445.csv` | 445 | SMB — worm/ransomware lateral movement |
| `isc_port_3389.csv` | 3389 | RDP — credential-stuffing / ransomware entry |
| `isc_daily_total.csv` | all | Daily total of all DShield reports (any port) |

Each port file: 1,435 lines (header + 1,434 daily rows), 2023-01-01 → 2026-12-04.

## Field meanings

Per-port files (`isc_port_*.csv`):

| Column | Type | Meaning |
|---|---|---|
| `date` | date (YYYY-MM-DD, UTC) | The day the counts refer to. The newest day may be incomplete. |
| `records` | int | Number of attack reports (sensor log entries) seen for that port that day. **This is the forecast target.** |
| `targets` | int | Number of unique destination (victim) IP addresses attacked on that port. |
| `sources` | int | Number of unique attacking source IP addresses observed. |
| `tcp_pct` | float | Percentage of the day's records for that port that arrived over TCP (vs UDP/other). Used as a data-quality signal, not modeled. |

`isc_daily_total.csv` has the same shape minus `tcp_pct`: `date, records, sources, targets`,
aggregated across all ports.

## Usage in this repo

`python aot_agent_full.py load` reads these CSVs into an embedded ClickHouse
(`aot.chdb`, gitignored, regenerable) table `aot.attacks (port, date, records, targets, sources)`.
The forecaster models `records` per port; `sources`/`targets` are available as covariates.

## Why these series are interesting

- **Truly unseen backtest window:** Timestral weights were published 2026-10-15, so everything
  from 2026-10-16 onward is data the model cannot have seen in training — a fair holdout.
- **Real volatility:** e.g. port 22 monthly mean moved from ~0.64M reports/day (Apr 2026) to
  ~1.67M (Sep 2026); the 8 Sep 2026 replay week peaked at 805,788 records vs a 514,846 average.
- Daily resolution over 3.9 years gives enough context for a 7–14 day horizon.