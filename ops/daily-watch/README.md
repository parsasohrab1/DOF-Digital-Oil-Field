# Daily product watch (SOGF / DOF)

Scheduled GitHub Actions job that runs smoke checks, dependency/security reports,
competitor/tech watch summaries, and updates a maturity scorecard. Publishes a
workflow artifact and upserts a single GitHub issue labelled `daily-watch`.

## What runs (basic mode — no secrets required)

1. **Smoke** — lightweight Python compile check + existing backend smoke tests when
   dependencies install successfully (falls back to syntax-only if install fails).
2. **Dependencies** — `pip` outdated report for root/backend requirement files;
   `npm outdated` / `npm audit --json` for `frontend/web` when `package.json` exists.
3. **Competitor / tech watch** — reads `config/watch-sources.json` and fetches public
   RSS/Atom or HTML title snippets (no API key). Failures are recorded, not fatal.
4. **Maturity scorecard** — updates working-tree `maturity-scorecard.md` log and
   copies `maturity-scorecard.updated.md` into the report folder for the artifact
   (no automatic commit/push to `main`).
5. **Report** — writes `reports/daily-YYYY-MM-DD.md` (artifact) and opens/updates
   issue titled `Daily product watch`.

## Optional secrets

| Secret | Purpose |
|--------|---------|
| `GITHUB_TOKEN` | Provided by Actions by default for issue upsert |
| `WATCH_HTTP_USER_AGENT` | Optional custom User-Agent for feed fetches |
| `NPM_TOKEN` | Only if private npm packages appear later |

Basic mode does **not** require Bright Data, OpenAI, or other paid APIs.

## Local test

```bash
cd /path/to/DOF-Digital-Oil-Field
python3 ops/daily-watch/scripts/run_daily_watch.py --outdir /tmp/dof-daily-watch
```

Useful flags:

- `--skip-tests` — only reports + watch + scorecard
- `--skip-network` — no feed fetches

## Schedule

Workflow: `.github/workflows/daily-product-watch.yml` — cron `0 5 * * *` (05:00 UTC)
plus `workflow_dispatch`.

## Honesty note

Maturity scores are engineering self-checks, not field validation. Do not treat a
green daily-watch as production readiness.
