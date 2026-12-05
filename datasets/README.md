# Datasets for "Ahead of the Attack" (fetched 2026-12-01)

Source: SANS Internet Storm Center / DShield API (https://isc.sans.edu/api/), no key needed.
Licence (from the API page): Creative Commons BY-NC-SA 4.0; commercial use to protect your own company is also allowed. A hackathon demo is fine. **Credit "SANS Internet Storm Center (DShield)" on the slide and in the README.**
Polite use: send a User-Agent with contact info; no strict rate limit, 429 under load.

Files (daily, 2023-01-01 → 2026-11-30, 1,430 days each, no gaps):
- `isc_port_22.csv`: SSH scanning/attacks. Columns: date, records (reports), targets, sources (attacking IPs), tcp_pct
- `isc_port_23.csv`: Telnet (IoT botnets)
- `isc_port_445.csv`: SMB
- `isc_port_3389.csv`: RDP
- `isc_daily_total.csv`: all reports per day: date, records, sources, targets

Why it's a good fit:
- **Truly unseen backtest:** Timestral weights were published on 2026-10-15 (per the competitor repo's check of Hugging Face). Everything from 2026-10-16 → 2026-11-30 (46 days) is data the model can't have seen. Say this in the demo.
- 3.9 years of context per series; it's daily, so the horizon is 7–14 days.
- Real swings: port 22 monthly mean went from ~0.64M reports/day (Apr 2026) to ~1.67M (Sep 2026).
- Multivariate: forecast `records` with `sources` as a past covariate; day-of-week as a known-future covariate.

Refresh on Friday evening (or on the day) with `cache/scratch/fetch_isc.sh` (change END).

Hourly option (not fetched): Cloudflare Radar API (attacks, HTTP traffic, hourly). Needs a free Cloudflare API token with Account > Radar > Read (developers.cloudflare.com/radar/get-started/first-request/). Luong would create the token himself; check Radar's data licence before using it.
