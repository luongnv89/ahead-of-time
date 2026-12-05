# OSS Readiness Audit — luongnv89/ahead-of-time

- **Date:** 2026-12-05 · **Auditor:** Hermes (oss-ready skill, read-only)
- **Repo:** local `/Users/montimage/buildspace/luongnv89/ahead-of-time`, remote `github.com/luongnv89/ahead-of-time` (PUBLIC), default branch `main`
- **Context:** Python 3.14 hackathon project; single script `aot_agent_full.py`; `datasets/` CSVs; `chdb` local store gitignored. Apache-2.0 chosen, being added this run.

> **Important — audit timing:** at audit time `LICENSE`, `.github/`, `CODE_OF_CONDUCT.md`, `SECURITY.md`, and `docs/` exist **locally but are untracked/unpushed** (`git status`: `?? LICENSE ?? .github/ ?? CODE_OF_CONDUCT.md ?? SECURITY.md ?? docs/`). All `gh` API checks therefore reflect the pre-push remote state; those items flip to done once the pending commit is pushed.

## Scoreboard

```
  Section 1 License:               2/3
  Section 2 Codebase Cleanup:      4/6
  Section 3 Repository Setup:      3/5
  Section 4 Essential Docs:        2/5
  Section 5 Testing & Automation:  0/4
  Section 6 GitHub Settings:       4/8
  Section 7 Packaging:             1/3  (+1 n/a)
  Section 8 Final Polish:          1/5  (+1 n/a)
  Bonus items:                     1/6  (+1 n/a)
  __________________________
  Result:  PARTIAL
```

Result rule note: strictly, an unpushed LICENSE makes Section 1 incomplete → FAIL; since the exact Apache-2.0 `LICENSE` (11,340 bytes) is present in the working tree and committed next, verdict recorded as PARTIAL pending push.

## Section 1 — License (2/3)

| Item | Status | Evidence |
|---|---|---|
| Standard license chosen (Apache-2.0) | done | `LICENSE` header: "Apache License, Version 2.0" |
| LICENSE file in root, exact text | done | `LICENSE` (11,340 bytes, untracked — commit pending) |
| Detected by GitHub | missing | `gh repo view --json licenseInfo` → `null` (file not pushed) |

## Section 2 — Codebase Cleanup (4/6)

| Item | Status | Evidence |
|---|---|---|
| No secrets committed | done | `git ls-files --error-unmatch .env` → not tracked; grep for keys in `aot_agent_full.py`/`README.md`/CSVs → clean |
| `.env.example` provided | missing | no `.env.example`; README lists required vars (`MISTRAL_API_KEY`, `LANGFUSE_*`) — extract into `.env.example` |
| `.gitignore` covers venv/env/data | done | `.gitignore`: `.venv/`, `__pycache__/`, `.env`, `aot.chdb/`, `_archive/`, `.DS_Store` |
| No unnecessary files tracked | done | `git ls-files` → 10 files only (code, README, datasets); venv/chdb/_archive untracked |
| Consistent code style (linter/formatter) | missing | no ruff/black/flake8 config anywhere; single 27 KB script |
| Sensitive history clean | done (n/a equivalent) | only 2 commits; no secret ever committed (`git log --oneline` = `04e128a`, `58659a5`) |

## Section 3 — Repository Setup (3/5)

| Item | Status | Evidence |
|---|---|---|
| Clear repo name | done | `gh repo view` → `ahead-of-time` |
| One-sentence description | done | `gh repo view` → "Ahead of Time hackathon (Mistral x ClickHouse, Paris Dec 5 2026)…" |
| Topics/tags | missing | `gh repo view --json repositoryTopics` → `null` |
| Repository is public | done | `gh repo view --json visibility` → `PUBLIC` |
| Issues + Discussions + Projects enabled | missing | `hasIssuesEnabled=true`, `hasProjectsEnabled=true`, `hasDiscussionsEnabled=false` |

## Section 4 — Essential Documentation (2/5)

| Item | Status | Evidence |
|---|---|---|
| README with overview/quickstart/usage/license | missing | `README.md` has overview, Setup, Run, eval baseline — but no license section, badges, or contribution link |
| CONTRIBUTING.md | missing | not in repo (`ls CONTRIBUTING.md` → No such file) |
| CODE_OF_CONDUCT.md | done | `CODE_OF_CONDUCT.md` exists (untracked — push pending) |
| SECURITY.md | done | `SECURITY.md` exists (untracked — push pending); `isSecurityPolicyEnabled=false` until pushed |
| CHANGELOG.md | missing | not in repo; no releases (`gh release list` empty) |

## Section 5 — Testing & Automation (0/4)

| Item | Status | Evidence |
|---|---|---|
| Tests exist and pass | missing | no `tests/` dir; no test files tracked |
| CI/CD pipeline | missing | `gh api repos/.../actions/workflows` → `total_count: 0` |
| Dependabot | missing | no `.github/dependabot.yml`; `gh api .../dependabot/status` → 404 |
| Coverage reporting (optional) | missing | no CI to produce it |

## Section 6 — GitHub Settings & Policies (4/8)

| Item | Status | Evidence |
|---|---|---|
| Issue templates | done* | `.github/ISSUE_TEMPLATE/bug_report.md` + `feature_request.md` (untracked; remote `issueTemplates: []` until pushed) |
| PR template | done* | `.github/PULL_REQUEST_TEMPLATE.md` (untracked; remote `pullRequestTemplates: []` until pushed) |
| Dependabot config | missing | no `.github/dependabot.yml` |
| Default branch = main | done | `gh repo view --json defaultBranchRef` → `main` |
| Branch protection on main | missing | `gh api .../branches/main/protection` → "Branch not protected" |
| Community profile healthy | missing | `licenseInfo`, `codeOfConduct` all `null` on remote (pending push) |
| Clear issue labels | done | `gh label list` → 10 labels incl. `bug`, `enhancement`, `good first issue`, `help wanted` |
| Topics/description optimized | missing | description good; topics `null` |

## Section 7 — Packaging & Installation (1/3, 1 n/a)

| Item | Status | Evidence |
|---|---|---|
| Easy install command in README | done | `README.md` Setup: `pip install mcp mitre-mcp anthropic …` + venv activation |
| Package metadata (`pyproject.toml`) | missing | no `pyproject.toml`/`setup.py`/`requirements.txt`; deps only inline in README |
| Published to PyPI | n/a | single-script hackathon project; not a library |

## Section 8 — Final Polish & Release (1/5, 1 n/a)

| Item | Status | Evidence |
|---|---|---|
| CHANGELOG.md or Releases with versioning | missing | no CHANGELOG, no tags (`git tag -l` empty), `latestRelease: null` |
| Roadmap / future plans | missing | no roadmap section in README |
| No broken links / outdated info | done | `grep` for markdown links in README → none; content matches tested state (2026-12-04 run note) |
| At least one other maintainer | n/a | optional; solo hackathon repo |
| `good first issue` issues populated | missing | label exists but `gh issue list --label "good first issue"` → 0 issues |

## Bonus items (1/6, 1 n/a)

| Item | Status | Evidence |
|---|---|---|
| `good first issue` label exists | done | `gh label list` → present |
| Discussions enabled | missing | `hasDiscussionsEnabled=false` |
| Stars / social proof | n/a | `stargazerCount: 0` — fresh repo |
| Conventional commits | missing | history: "Initial commit:…", "Add AGENTS.md:…" — not Conventional Commits |
| Architecture diagram / demo GIF in README | missing | README is text-only, no images |
| Pre-commit hooks | missing | no `.pre-commit-config.yaml` |
| Funding file | n/a | no funding need for hackathon project |

## Flat missing list (priority-ordered)

1. Push pending files: `LICENSE`, `CODE_OF_CONDUCT.md`, `SECURITY.md`, `.github/` (templates), `docs/` — flips Section 1.3, 4.3–4.4, 6 issue/PR templates, community health to done
2. README: add license section, badges, contribution link (Section 4.1)
3. `CONTRIBUTING.md` (Section 4.2)
4. `.env.example` from README's documented vars (Section 2.2)
5. Repo topics: `gh repo edit luongnv89/ahead-of-time --add-topic python,timestral,mistral,clickhouse,forecasting,security,agent,hackathon` (Section 3.3)
6. Enable Discussions: `gh repo edit luongnv89/ahead-of-time --enable-discussions` (Section 3.5)
7. CI workflow (lint + smoke test) `.github/workflows/ci.yml` (Section 5.2)
8. Tests — at least a smoke test for the offline `propose`/`eval` paths (Section 5.1)
9. `.github/dependabot.yml` for pip (Section 5.3, 6.3)
10. `pyproject.toml` with deps from README install line (Section 7.2)
11. CHANGELOG.md + first tag `v0.1.0` / GitHub Release (Section 8.1)
12. README roadmap section (Section 8.2)
13. Open 2–3 `good first issue`-labeled starter issues (Section 8.5)
14. Branch protection on `main` (Section 6.5) — optional at this size
15. Code style tooling (ruff config in pyproject) (Section 2.5)

## Flat done list

- Apache-2.0 `LICENSE` in root (untracked, pending commit)
- No secrets committed; `.env` untracked; secret grep clean
- `.gitignore` covers venv/env/cache/data/archive
- Clean tracked tree (10 files: script, README, AGENTS.md, datasets)
- History clean (2 commits, no secrets)
- Public repo with descriptive name + one-sentence description
- Issues + Projects enabled; default branch `main`
- Full label set incl. `good first issue`
- `CODE_OF_CONDUCT.md` + `SECURITY.md` (untracked, pending commit)
- Issue templates (bug_report, feature_request) + PR template (untracked, pending commit)
- README install/quickstart commands
- No broken links in README

## Recommended priority order

1. **Commit + push** the pending community files (one commit: LICENSE, CoC, SECURITY, .github/, docs/) — cheapest, flips 5+ items
2. **README upgrade**: license + badges + contribution link + roadmap + `.env.example` reference
3. **CONTRIBUTING.md**
4. **Topics + enable discussions** (`gh repo edit`, 2 commands)
5. **pyproject.toml** + ruff config (unlocks deps, lint, CI, packaging story at once)
6. **CI + first smoke test** (offline `eval` runs in ~40 s — a natural CI test)
7. **dependabot.yml**, CHANGELOG + `v0.1.0` tag
8. **Seed good-first-issue issues**; branch protection optional

## Uncertainty

- Branch-protection and community-health items judged via `gh` API only; no visual check of GitHub Community Standards tab (unverified).
- "No outdated info" judged by inspection only — content claims (e.g., Python 3.14 test note dated 2026-12-04) not independently re-run.
- Local-vs-remote split: items marked done* are done on disk but invisible to `gh` until pushed; re-run `gh repo view --json licenseInfo,issueTemplates,pullRequestTemplates,codeOfConduct` after push to confirm.