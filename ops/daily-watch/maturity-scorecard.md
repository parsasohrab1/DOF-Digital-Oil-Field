# Maturity scorecard — SOGF / DOF

**Last automated update:** pending first daily-watch run
**Baseline TRL (assessment):** 4–5  
**Market readiness (assessment):** near-pilot — not full enterprise entry

> Honesty: this file tracks engineering evidence in-repo. It does **not** prove field deployment, paid pilots, or certifications.

## Criteria

| ID | Criterion | Target | Status | Evidence / next action |
|----|-----------|--------|--------|------------------------|
| T1 | Runnable microservices + gateway | Health endpoints / compose | partial | Keep smoke tests green; document required services for demo |
| T2 | Automated tests in CI | Smoke + unit on PR | partial | Existing `smoke-tests.yml` / `backend-ci.yml` |
| T3 | Frontend builds without mock-only mode | Real API path default | gap | Remove silent mock fallback for customer demos |
| T4 | SCADA/OPC-UA integration proven on real tags | Field or hardware-in-loop | gap | Pilot SOW with operator tag list |
| T5 | Latency KPI measured on real stream | P95 target documented | gap | Measure vs historian; do not claim <100ms field yet |
| T6 | Alert quality (false positive) baseline | ≤30% goal documented | gap | Needs labeled ops feedback from pilot |
| T7 | On-prem / disconnected mode exercised | Drill documented | partial | Docs exist; schedule quarterly disconnect drill |
| T8 | OT/ICS security review | Checklist + remediations | partial | `SECURITY_CHECKLIST.md` — external review TBD |
| M1 | Named pilot operator | LOI or SOW | gap | Founder / BD |
| M2 | Public or sharable case study | 1 approved | gap | After pilot |
| M3 | Pricing package | Pilot + annual support | gap | Founder |
| M4 | Unified SOGF/OGIM narrative | Single pitch | done | Pitch pack merges brands |

## Scoring hint (informal)

- **TRL move 5→6:** T3 + T4 + M1 with live data (no mock).
- **Market entry:** M1 + M2 + stable T5/T6 on pilot wells.

## Daily-watch notes

_Automated runs append a short note below._

<!-- DAILY_WATCH_LOG_START -->
<!-- DAILY_WATCH_LOG_END -->
