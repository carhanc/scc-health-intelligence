# TASKS.md — Phase Checklist and Acceptance-Criterion Mapping

Rules: a checkbox may only be marked `[x]` when test, audit, or browser evidence exists (recorded inline or referenced by file/command). Nothing is marked complete on the basis of "the code was written." This file is updated at the start and end of every phase per `docs/07_BUILD_PHASES.md`.

Legend: **AC-ref** = acceptance-criterion section in `docs/06_ACCEPTANCE_TESTS.md`.

---

## Mobile-clinic planner (DEC-093, 2026-12-24)

- [x] Precomputed grid and audit suite. Evidence: `pipelines/tests/test_clinic_planner*.py`; audit suite passed on a copy of release `data-prod-20261021T054317Z`.
- [x] API routes and `/clinics` page. Evidence: `apps/api/tests/test_clinic_planner_routes.py`, `apps/web/e2e/clinics.spec.ts` (desktop, mobile, axe).
- [x] Bundled results so the page works before the server is updated (DEC-094). Evidence: `apps/web/test/planner-snapshot.test.ts`, fallback tests in `apps/web/e2e/clinics.spec.ts`.
- [ ] Optional: owner updates the Google Cloud server so the planner is served by the API.

---

## Phase 0 — Discovery, source verification, architecture approval

- [x] Read `CLAUDE.md` and `docs/00`–`09` in order. Evidence: full read-through this session.
- [x] Verify current official source pages for all Tier 1/2 sources (16 sources). Evidence: `docs/data/source-verification.md`, three parallel research-agent passes, 2026-07-11.
- [x] Confirm clean-room boundary (no sibling-repo access). Evidence: `DECISIONS.md` DEC-001; no tool call in this session referenced `scc-caregap-atlas`.
- [x] Produce `PLAN.md`, `TASKS.md`, `DECISIONS.md`, `RISK_REGISTER.md`, `docs/data/source-verification.md`. Evidence: this commit.
- [ ] Produce `STATE.md`, `DATA_DICTIONARY.md` skeleton, `MODEL_CARD.md` skeleton, `docs/design/information-architecture.md`, `docs/design/user-flows.md`, `docs/architecture/*.mmd`. **In progress this session.**
- [x] User approval of plan. Evidence: plan approved 2026-07-11 via ExitPlanMode.

**Gate 0: PASS** once the remaining artifacts above are committed.

---

## Phase 1 — Repository foundation and reproducible developer experience

- [x] Monorepo structure created per `PLAN.md` §3 (AC-ref §3 repository acceptance). Evidence: `apps/`, `packages/`, `pipelines/`, `config/`, `tests/`, `.github/workflows/` scaffolded and committed.
- [x] `.nvmrc` (Node 22), `.python-version` (3.12), `pnpm-workspace.yaml`, root `pyproject.toml`/`uv.lock`, `package.json`/`pnpm-lock.yaml` committed and pinned. Evidence: `uv sync` and `pnpm install` both resolve cleanly from these files.
- [x] `scripts/bootstrap_macos.sh` — idempotent, explains changes before making them, installs Homebrew/uv/Corepack-pnpm as needed. Evidence: ran twice on this machine (which started at Node 20.16/Python 3.9, no uv/pnpm — a genuine fresh-clone-equivalent test); installed node@22.23.1, pnpm 11.12.0, uv 0.11.28, Python 3.12.13; second run was a clean no-op confirming idempotency. See STATE.md and DEC-011/RISK-011 for the Rosetta/x86_64-Homebrew finding.
- [x] `scripts/check_clean_room.py` — CI guard against sibling-repo path references (DEC-001). Evidence: `uv run python scripts/check_clean_room.py` passes; wired into `make audit` and `.github/workflows/ci.yml`.
- [x] `Makefile` with `bootstrap/data/demo/dev/test/audit/export-demo` targets. Evidence: all seven targets exist and run without error; `bootstrap`/`dev`/`test`/`audit` are fully functional for Phase 1 scope, `data`/`demo`/`export-demo` truthfully report "not implemented until Phase N" rather than silently no-op-ing.
- [x] Minimal vertical slice: Next.js shell, FastAPI `/api/v1/health` route, DuckDB connectivity check, one typed API request rendered in the shell. Evidence: `apps/web/app/page.tsx` + `system-status.tsx` + `lib/api.ts`; `apps/api/src/scc_health_api/routes/system.py` + `db.py`; verified end-to-end via curl with both dev servers running together (`make dev`) — API returns correct/truthful JSON including an honest "warehouse not connected yet" state, web page renders with the system-status component present.
- [x] Ruff, mypy/pyright, ESLint, Prettier configured and passing on the scaffold. Evidence: `make lint` and `make typecheck` both clean (`All checks passed!` / `Success: no issues found in 20 source files` / `tsc --noEmit` clean / `eslint .` clean).
- [x] GitHub Actions workflow written: lint, types, unit tests, build. Evidence: `.github/workflows/ci.yml` mirrors the exact local commands verified above. **Not yet proven on a real Actions runner** — no GitHub remote configured this session; flagged as an open item in STATE.md, not silently claimed as fully done.
- [x] `.env.example` with credential names only, no values. Evidence: committed, contains six optional credential names (all blank) plus non-secret local path/port defaults.
- [x] No secrets, no absolute user paths committed. AC-ref §3. Evidence: `git status`/`git diff` reviewed before commit; the one file with an absolute machine-specific path (`.claude/dev_web_local_preview.sh`, used only to work around a local Preview-tool sandboxing issue) is gitignored and was never staged.

**Gate 1 status: PASS**, with one open sub-item (CI not yet run on a real GitHub Actions runner — locally-equivalent-verified only) and one deferred item (full in-browser visual walkthrough — not a Phase 1 requirement; Phase 1 explicitly says "do not build final visual components yet," and no browser tool was available in this session's environment anyway). `make bootstrap && make dev` succeeds; `STATE.md` has exact next steps.

---

## Phase 2 — Geography spine, provenance system, data contracts

- [x] Canonical tract/ZCTA/place/supervisor-district dimensions built from TIGER2020 (DEC-004). AC-ref §5. Evidence: `geo.tracts` (408 rows), `geo.places` (30), `geo.zctas` (70), `geo.county` (1), `geo.supervisor_districts` (5) loaded and audited. State/federal legislative districts deferred — not required by Phase 2 scope (optional per `docs/00_PRODUCT_CHARTER.md` §8.2).
- [x] All GEOIDs stored as 11-char strings; leading-zero preservation tested. AC-ref §5. Evidence: `geography_audits.py::_audit_leading_zeros_and_duplicates` passes (408/408, length range [11,11]); verified across Parquet → DuckDB → JSON API response chain via `test_geography_routes.py`.
- [x] Census ZCTA-to-tract relationship crosswalk (default) implemented and weight-sum-checked (DEC-005). Evidence: `geo.crosswalk_zip_tract` (638 rows), `crosswalk_weight_sums` audit passes (0 out-of-range). HUD optional crosswalk path explicitly deferred (DEC-014) pending a `HUD_USER_TOKEN`.
- [x] Source-adapter base protocol (`discover/fetch/validate_raw/normalize/quality_checks`) implemented. Evidence: `pipelines/src/scc_health_pipeline/sources/base.py` + 6 concrete adapters, each with a fixture-based contract test (`test_source_adapters_contract.py`, 11 tests passing) built from real (not fabricated) subsets of live-fetched data.
- [x] `DATA_MANIFEST.json` schema implemented and populated for geography sources. Evidence: 6 entries with publisher/landing_page/checksum/license/status, served via `/api/v1/sources`.
- [x] Deterministic demo snapshot built from real retrieved public data (not fabricated), clearly labeled. Evidence: `data/demo/geography/*.parquet` (3.2MB, real Phase 2 output frozen at snapshot time, DEC-016), `make demo` builds a separate `scc_health_demo.duckdb` with zero network access, every API response carries `data_mode: "live"|"demo"`.
- [x] Internal data explorer or CLI showing source status/freshness/row counts. Evidence: `/api/v1/sources` (manifest-backed) + `make audit`'s printed summary + `/api/v1/geographies/*` responses.
- [x] Geography API endpoints + frontend selector (beyond original Phase 2 scope list, added per this session's explicit instructions). Evidence: `/api/v1/geographies/{search,tract,place,supervisor_district,.../boundary}`, `apps/web/app/explore` search UI with URL-persisted selection, truthful loading/error/empty states, 9 API integration tests passing.

**Gate 2 status: PASS.** Geometry/coverage audits pass (18/18 checks green, 100% spatial-join coverage); every tract has a canonical 11-digit GEOID; crosswalk weights sum within tolerance (accounting for cross-county ZCTAs, documented in `docs/methods/geography.md`); demo snapshot runs offline with zero network access (verified). One caveat: no in-browser visual verification was possible this session (DEC-017/RISK-012) — HTTP-level and automated-test verification was used instead; a true visual pass is deferred to Phase 5's gate, which is where the build-phases document first requires it.

---

## Phase 3 — Core data ingestion

- [x] TIGER/Line 2020 boundaries — Phase 2.
- [x] Census ZCTA-tract relationship file — Phase 2.
- [x] ACS 5-year 2020–2024, keyless bulk Summary File path (DEC-003), 3 representative tables (B01003 total population, B17001 poverty, B18101 disability) — narrowed scope, DEC-020. Evidence: `acs_5year.py`, geo crosswalk 408 rows, B01003 408, B17001 24,072, B18101 15,912 (all in `social.acs_observations`, 40,392 total rows), MOE→SE hand-verified, `test_acs_5year_contract.py` (3 tests).
- [x] CDC PLACES 2025 (tract dataset `cwsq-ngmh`). Evidence: `cdc_places.py`, 16,320 rows, `test_cdc_places_contract.py` (5 tests).
- [x] CDC/ATSDR SVI 2022 (ArcGIS FeatureServer). Evidence: `cdc_atsdr_svi.py`, 408/408 tracts, `test_svi_contract.py` (4 tests).
- [x] California Healthy Places Index 3.0 — **documented-blocked**, no automatable keyless path (DEC-018, RISK-013). Evidence: `ca_hpi.py`, `test_ca_hpi_blocked.py` (4 tests), truthful `"status": "unavailable"` manifest entry.
- [x] CalEnviroScreen 5.0 final (non-draft — DEC-007, re-verified live at Phase 3 implementation time). Evidence: `calenviroscreen.py`, 408/408 tracts, draft-URL-rejection guard, `test_calenviroscreen_contract.py` (4 tests).
- [x] HCAI facility attributes (CC-BY, dynamic CKAN discovery + spatial join). Evidence: `hcai_facility_attributes.py`, 204 SCC facilities, `test_hcai_facility_attributes_contract.py` (2 tests).
- [x] HCAI Emergency Department patient-county encounters (OPA terms), 4 breakdowns (disposition/race/sex/payer). Evidence: `hcai_ed_patient_county.py`, 796 rows incl. 2 real suppressed rows preserved as null (never zero), `test_hcai_ed_patient_county_contract.py` (4 tests).
- [x] HCAI Emergency Department facility-profile pivot (OPA terms). Evidence: `hcai_ed_facility_profile.py`, 9 SCC facility rows, `test_hcai_ed_facility_profile_contract.py` (4 tests).
- [x] HCAI patient-origin/market-share pivot profile (OPA terms), ambulatory-surgery exclusion disclosed inline. Evidence: `hcai_patient_origin.py`, 31,462 rows, `test_hcai_patient_origin_contract.py` (3 tests).
- [x] HRSA health center service-delivery sites. Evidence: `hrsa_health_centers.py`, 98 SCC sites, `test_hrsa_health_centers_contract.py` (2 tests).
- [x] HRSA HPSA (primary care/dental/mental health) + MUA/P shortage designations, kept as separate typed tables per source registry guidance. Evidence: `hrsa_shortage_areas.py`, 148 HPSA rows (31/17/100) + 48 MUA/P rows, `test_hrsa_shortage_areas_contract.py` (5 tests).
- [x] VTA static GTFS (stops/routes/trips/stop_times/calendar + derived frequency summary), foreign-key integrity checked. Evidence: `vta_gtfs.py`, 3,345 stops / 72 routes / 11,085 trips / 427,720 stop_times, `test_vta_gtfs_contract.py` (6 tests).
- [x] Santa Clara County GIS Hub — supervisor districts done in Phase 2; Parks/Community Service Districts layers verified live but deferred (DEC-021).
- [x] USDA SNAP retailer locator (FNS→FNA rebrand handled). Evidence: `usda_snap_retailers.py`, 2,163 historical SCC records / 796 currently authorized, `test_usda_snap_contract.py` (3 tests).
- [ ] HUD USPS ZIP crosswalk (optional enhancement) — still deferred, DEC-014.
- [ ] OpenStreetMap/Overpass supplemental layer — deferred to Phase 6 (Access Lab), where it is actually consumed.

Each implemented adapter: [x] contract test, [x] offline fixture built from real data, [x] manifest entry, [x] retry/backoff (`http_fetch.py`), [x] content-type validation, [x] cache reuse verified (second `make data` run reused cached raw artifacts). AC-ref §4.

- [x] Orchestration + warehouse loading: `run_core_sources_pipeline.py` runs every adapter end-to-end and loads 17 tables into `warehouse/scc_health.duckdb` across `health`/`context`/`social`/`resources`/`utilization` schemas; wired into `make data` alongside the Phase 2 geography pipeline.
- [x] Phase 3 data-quality audit suite (`audits/core_sources_audits.py`): expected-table/row-count checks, orphan-geography checks, all-null-column detection with a hand-verified explained-exception list (DEC-019), PLACES percentage/CI bounds, ACS MOE/estimate non-negativity + retention-rate, HCAI suppression-never-zero, coordinate-bounds checks, manifest-provenance completeness. Wired into `make audit`.
- [x] Freshness/vintage-transparency audit (`audits/vintage_audits.py`): classifies every source into unavailable/draft/intentional_older/newest_verified/lagged/stale, keeping source_vintage (observation period) and retrieved_at (fetch time) always distinguished. 7 unit tests (`test_vintage_audits.py`).
- [x] API extensions: `/api/v1/sources` now reports `freshness_state`, `release_date`, `row_count`, `warehouse_tables` per source; new `/api/v1/data-explorer` (table list with live row/column counts) and `/api/v1/data-explorer/{schema}/{table}` (bounded 50-row preview). 4 integration tests (`test_source_status_routes.py`).
- [x] Frontend internal data-explorer page (`apps/web/app/data`): sources table with freshness badges, browsable warehouse-table list grouped by schema, live bounded table preview. Functional Phase 3 transparency tool, not final Phase 5 design.

**Gate 3 evidence:** 16 of 18 named sources implemented and loaded with real live data (2 explicitly deferred with a documented reason: HUD crosswalk optional-enhancement DEC-014, OSM deferred to Phase 6 where consumed; HPI is implemented as a documented-blocked adapter, not silently missing). Every metric column that reached the warehouse carries source/vintage/retrieval-time provenance via `DATA_MANIFEST.json` and `/api/v1/sources`. ACS MOEs (100% retention) and PLACES CIs retained. HCAI suppression preserved as null, verified by an automated audit that actively rejects the suppressed-as-zero anti-pattern. Data explorer (`/api/v1/data-explorer`) accurately reports live row/column counts against the real warehouse. No production metric derived from mock/fabricated data — the only intentionally-blocked source (HPI) is visibly `unavailable`, not silently absent. 100/100 tests passing (`pytest apps/api/tests pipelines/tests`), `ruff check .` / `uv run mypy` / `pnpm -r lint` / `pnpm -r typecheck` all clean, full `make data` + `make audit` run green end to end. One caveat carried from Phase 2: no in-browser visual verification was possible this session either (RISK-012 persisted across all three sessions with the same environment-level root cause) — verified instead via curl against every new endpoint, dev-server 200 checks, and the full automated test/lint/typecheck suite. Second caveat: `make demo` (offline snapshot mode) still covers geography only — Phase 3 sources are available in `live` mode (`make data`) but have not yet been frozen into an offline demo snapshot; this is an honest, disclosed gap (Makefile echoes it explicitly), not a silent one.

---

## Phase 4 — Analytics foundation, uncertainty, explainability

- [x] `config/metrics.yml` metric registry populated (25 metrics across 5 domains). AC-ref §6. Evidence: `metrics/registry.py` loader + validator, `test_metric_registry.py` (8 tests incl. live-registry parse + warehouse validation), `run_analytics_pipeline.py` output "25 metrics validated against the warehouse."
- [x] Domain scores (health burden, access barriers, resource accessibility, environmental burden, workforce shortage, data confidence) implemented with subdomain equal-weighting. AC-ref §7. ED utilization pressure not built as a tract-level domain — documented gap, DEC-023/RISK-015 (HCAI ED data is county-level only, Santa Clara is the only county present). Evidence: `scoring/domain_scores.py`, `test_domain_scores.py` (4 hand-calculated tests), live: `analytics.domain_scores` 2,040 rows (5×408).
- [x] ACS MOE→SE and PLACES CI→SE conversions implemented and unit-tested against hand-calculated fixtures (Phase 3, reused). AC-ref §8. Evidence: `uncertainty/moe.py`, `test_moe.py` (9 tests).
- [x] Monte Carlo uncertainty propagation, deterministic seed, reproducibility test (same seed → identical output). Evidence: `uncertainty/monte_carlo.py` (500 draws, seed 42), `test_monte_carlo.py` (6 tests incl. `test_monte_carlo_reproducible_under_fixed_seed`), live: `analytics.monte_carlo_results` 2,856 rows, every row persists seed/n_draws.
- [x] Sensitivity: 5 named weight presets + Dirichlet random-weight sampling, rank-stability labels. AC-ref §9. 5th preset renamed `systemic_pressure_first` (DEC-028, no tract-level utilization domain to weight). Evidence: `scoring/sensitivity.py` (1,000 Dirichlet draws, seed 42), `test_sensitivity.py` (8 tests incl. a statistically-verified Dirichlet-probability approximation), live: `analytics.preset_scenario_scores` 2,040 rows, `analytics.weight_sensitivity_results` 2,856 rows, `analytics.stability_labels` 2,856 rows.
- [x] Explainability: score decomposition (raw value, percentile, contribution, uncertainty, missing components, scenario config hash) for every domain/scenario score. AC-ref §7. Evidence: `scoring/explainability.py`, `test_explainability.py` (4 tests, including a hand-calculated proof that metric contributions sum exactly to the scenario score), live cross-check: `analytics_audits.py::_audit_contributions_sum_to_scenario_score` passes against all 66,504 `analytics.metric_contributions` rows; re-verified end-to-end through the live API in `test_analytics_routes.py::test_explain_score_for_top_ranked_tract`.
- [x] Tautology guard: automated audit flags any validation whose "independent" outcome is also a score input. AC-ref §12. Evidence: `validation/tautology_guard.py`, `test_tautology_guard.py` (5 tests, both direct metric_id reuse and same-underlying-column near-tautology), wired into `validation/correlation_diagnostics.py` (refuses to compute, not just flag) and `analytics_audits.py::_audit_tautology_guard_enforced`; live: all 7 `analytics.correlation_diagnostics` rows have `is_tautological=false`.
- [x] `MODEL_CARD.md` populated: scoring method, uncertainty, sensitivity, decision-engine capabilities, preliminary (convergent-validity) results, and Phase-4-specific limitations. Full independent (criterion-validity) validation remains Phase 7.

**Beyond the original Phase 4 checklist (added per this session's explicit "resource optimization framework"/"intervention prioritization engine"/"decision-engine API" requirements):**

- [x] Data-confidence scoring (docs §4.7/§8.4), computed alongside every domain/scenario score, never treated as need. Evidence: `scoring/data_confidence.py`, live: `analytics.data_confidence` 2,856 rows, all within [0,1] (audited).
- [x] Structured recommendation engine exposing contributing metrics/weights/uncertainty/assumptions/limitations/evidence/provenance. Evidence: `scoring/recommendations.py`, `test_recommendations.py` (4 tests), live via `/api/v1/scenarios/{id}/recommendations`.
- [x] Correlation diagnostics (Spearman/Pearson + bootstrap CI) as a preliminary convergent-validity check against CDC/ATSDR SVI, tautology-guarded. Evidence: `validation/correlation_diagnostics.py`, `test_correlation_diagnostics.py` (5 tests), live: 7 real results (r=0.66-0.81, all non-tautological).
- [x] Location-allocation (OR-Tools maximal-covering) optimizer with equity constraints, straight-line distance, real VTA transit-hub candidates. Evidence: `optimization/location_allocation.py`, `test_location_allocation.py` (6 tests incl. an equity-constraint-changes-the-solution test), live: 3 real solved runs including one correctly INFEASIBLE result.
- [x] Decision-engine/explainability API: `/api/v1/scenarios`, `/api/v1/domains`, `/api/v1/scenarios/{id}/scores`, `/api/v1/scenarios/{id}/tracts/{tract}/explain`, `/api/v1/scenarios/{id}/recommendations`, `/api/v1/optimization/runs`, `/api/v1/validation/correlation-diagnostics`. Evidence: `routes/analytics.py`, `test_analytics_routes.py` (9 integration tests against the live warehouse).
- [x] Phase 4 analytics audit suite wired into `make audit`: score-bounds checks, coverage-suppression-not-silently-zero checks, uncertainty-field-presence checks, provenance checks, tautology-guard enforcement, scenario/registry consistency, contribution-sum identity, Monte Carlo reproducibility metadata. Evidence: `audits/analytics_audits.py`, live: all checks pass against the full warehouse.
- [x] Analytics pipeline orchestration wired into `make data`. Evidence: `run_analytics_pipeline.py`, live run loads 13 `analytics.*` tables end to end.

**Gate 4 evidence:** 193/193 tests passing (`pytest apps/api/tests pipelines/tests`), `ruff check .`/`ruff format --check .`/`uv run mypy` all clean across 86 source files, full `make data` (geography + core sources + analytics) and `make audit` (4 suites: geography, core-sources, vintage, analytics) run green end to end against live data. Analytics unit tests pass against hand-calculated fixtures (domain-score cascade, scenario weighted-average renormalization, Monte Carlo reproducibility, Dirichlet sensitivity probabilities, explainability contribution-sum identity, tautology guard positive/negative cases, location-allocation optimizer). Uncertainty simulation is reproducible (same seed → bit-identical output, directly unit-tested). Score decomposition sums correctly (unit-tested AND live-audited against all 66,504 real contribution rows AND re-verified through the live API). Missing inputs never silently become zero (domain scores below the coverage threshold are `NULL`; metrics below `minimum_coverage` are excluded entirely with a logged reason; audited). One caveat carried forward: no in-browser visual verification was possible this session either (RISK-012, same environment-level root cause across 4 consecutive sessions) — Phase 4 added no new frontend UI (API-only per this session's explicit scope), so this is lower-stakes than in Phase 1/2/3, but is noted for completeness. Second caveat: Phase 4 `analytics.*` tables have no offline demo snapshot yet (DEC-035/RISK-019), disclosed via a truthful 503 rather than fabricated demo data.

---

## Phase 5 — Design system and first complete vertical slice (Overview + Explore) — CLOSED

- [x] Design tokens, accessible component library, app shell/navigation.
- [x] Overview page: task cards, freshness indicator, county snapshot, guided examples, saved-workspace reopen. AC-ref §13 Overview. (Saved-workspace reopen ships as shareable URL state, per the Explore pattern; Overview itself has no persisted per-user state to reopen.)
- [x] Explore page: map + table alternative, geography search, lens selector, layer panel, geography profile drawer, driver explanation, compare mode, shareable URL state. AC-ref §13 Explore.
- [x] Empty/loading/stale/unavailable/error states designed and implemented.
- [x] Mobile/tablet/desktop responsive behavior verified in-browser (Playwright, real Chromium) at all 6 required widths (1440/1280/1024/768/390/320) — 24 checks × 2 browser projects, zero horizontal overflow, all workflows completable at every width.
- [x] Keyboard-only navigation verified; axe accessibility tests passing with zero serious/critical violations — 9 accessibility checks × 2 projects, `apps/web/e2e/accessibility.spec.ts`.
- [x] Nav IA decision finalized (DEC-036) with browser-review evidence (real Playwright clicks through all 9 nav destinations, `apps/web/e2e/nav-coming-soon.spec.ts`).
- [x] Decision on Utilization Lab nav placement recorded (DEC-036: top-level item, Phase 7).

**Gate 5 evidence:** The literal original ask (screenshots recorded in a `UX_REVIEW.md`) could not be fulfilled — Claude Preview remains blocked by a macOS TCC permission gap the assistant cannot grant itself (RISK-012). The functional intent is fulfilled by a stronger substitute: Playwright drives a real, independent Chromium browser (not subject to the same sandbox restriction) through the exact required first-time-user tasks — search a place and understand the tract profile, compare two tracts — with 63 end-to-end test cases (126 runs across desktop and touch-emulated mobile) covering all 8 required usability tasks, documented with real pass/fail results and friction found in `docs/design/usability-testing.md`. Final visual/aesthetic polish judgment (the one thing no automated tool can verify) is handed to the user as `docs/design/manual-visual-review-checklist.md`, not claimed as passed here.

**Phase 5 hotfix (DEC-041, RISK-020):** A release-blocking defect was found in the map's tract-selection path after the initial Phase 5 build: clicking a tract showed a correct hover popup but the detail panel failed with "Tract tract not found." Root cause: a parameter-count mismatch between `ExploreMap`'s two-argument `onSelect` callback type and the one-argument function actually passed to it silently discarded the real GEOID and substituted the literal string `"tract"`. Fixed by introducing one canonical `SelectedGeography` model (`apps/web/app/explore/selection.ts`) used by every selection entry point (map, table, search, comparison, URL state), plus boundary-level GEOID validation and structured 404 error bodies from the API. See DEC-041 for the full writeup.

**Phase 5 closeout (DEC-042):** Playwright (`@playwright/test` + `@axe-core/playwright`) adopted as the primary automated browser-verification path, `make test-e2e` wired up. A full content/plain-language audit removed internal build-phase numbers, raw snake_case domain keys, an internally-leaked implementation instruction in a scenario description, and internal filename/schema references from 25 metrics' citations (the pipeline was re-run to bake the correction into the warehouse). Nine real defects were found and fixed via real-browser testing (full list in DEC-042): a CORS origin mismatch, a missing map-pan-to-selection feature (usability Task 1 would have failed outright), a WCAG AA contrast failure, a non-keyboard-focusable scrollable region, a duplicate-`id` label-association bug, an invalid-HTML hydration error, a broken ARIA radiogroup keyboard pattern, a real 1024px responsive layout overflow, and the citation/limitations content leak. Final verification: `make lint`/`typecheck`/`test` (199 backend + 39 frontend)/`audit`/`build` all pass; `make test-e2e` 124/126 passing with 2 honest skips (0 failures) across desktop and mobile Chromium; production build clean; no console errors, hydration warnings, or broken routes.

All required documentation exists and describes the real implementation: `docs/design/design-system.md`, `component-inventory.md`, `content-style-guide.md`, `usability-testing.md`, `manual-visual-review-checklist.md`, `docs/user-guide/overview.md`, `docs/user-guide/explore.md`.

---

## Phase 6 — Access Lab, routing, catchments, intervention placement — CLOSED

Architecture decisions recorded before implementation (DEC-043 through DEC-045, RISK-021/RISK-022): OSMnx+NetworkX for real walking/driving network routing (not R5/OpenTripPlanner — judged out of proportion to session scope); a labeled scheduled-service proxy for transit; population-weighted origins from the Census Bureau's own CenPop2020 block-group mean-center-of-population file (no self-computed weighting needed); libraries/community-centers/senior-centers/pharmacies documented as an unavailable source category this session (County GIS services 403'd every automated fetch attempt; no ArcGIS Hub catalog substitute found), not fabricated.

- [x] Resource deduplication (facilities/resources by coordinates/name/address/source priority). Implemented: `pipelines/src/scc_health_pipeline/resources/{name_match,canonicalize}.py` + `run_resource_canonicalization.py`, wired into `make data` after `run_core_sources_pipeline`. Live result: 277 raw HCAI/HRSA/SCC-clinic clinical-care records -> 170 canonical facilities (72 multi-source matches, 0 rejected), plus 796 SNAP food retailers and 3,241 VTA transit stops passed through the same pipeline (single-source, 1:1). Tier-1 exact-name+address and tier-2 spatial+name-similarity-fallback matching implemented; geographic proximity alone never merges (tested and audited — see `test_close_but_dissimilar_names_are_flagged_not_merged`, audit check `no_merge_decided_on_proximity_alone`). Full source lineage retained in `resources.facility_source_crosswalk`; every merge/non-merge decision logged in `resources.facility_duplicate_review`. 8 live audits added (`audits/resource_canonicalization_audits.py`, wired into `make audit`), all passing. 16 new unit tests (`test_name_match.py`, `test_canonicalize.py`), all passing. Known limitation: anchor-based (not fully pairwise) group formation — see RISK-023.
- [x] Straight-line baseline + OSM-network walking/driving travel times, with explicit method labeling (never silently substituted). AC-ref §10. Implemented: `pipelines/src/scc_health_pipeline/routing/network_osm.py` (typed `NetworkRouteResult`, distinct `osm_network_walk`/`osm_network_drive` method labels vs. `straight_line.METHOD_LABEL`; `route_between_points()` one-to-one and `shortest_distances_from_origin()` efficient one-to-many; both return `status="unavailable"` with a stated reason on routing failure or off-network snap, never raise or silently substitute) + `run_build_network_graphs.py` (live full-Santa-Clara-County OSMnx/Overpass extracts, cached to `data/raw/osm_network/{mode}_graph.graphml` with sha256+`DATA_MANIFEST.json` provenance: drive 45,836 nodes/109,872 edges, walk 277,444 nodes/788,154 edges, both live-verified). Real bug found and fixed via live end-to-end verification: OSMnx's default speed imputation is vehicle-oriented and produced an implied ~22 mph "walking" pace; fixed with a constant 5 km/h walking-speed assignment (re-verified: 3.11 mph implied pace). Drive routing free-flow-only (no congestion modeling) — RISK-024. 8 new unit tests against synthetic graphs (`test_network_osm.py`) + 9 new live audits (`audits/network_graph_audits.py`, wired into `make audit`), all passing. DEC-046.
- [x] VTA GTFS-based transit accessibility (scheduled-service proxy, labeled as such given no confirmed realtime feed). Implemented: `pipelines/src/scc_health_pipeline/routing/transit_access.py` — real GTFS weekday-daytime (07:00-19:00 Monday) headway per stop from the full `transit_stop_times`/`transit_trips`/`transit_calendar` tables (427,720 stop-time rows), categorized into plain-language service levels; `nearest_transit_access()` links a population origin to its best-served walkable stop via the real OSM walk network (task above), not a second straight-line estimate. Live-verified: 3,214/3,241 stops have weekday-daytime service; 5 real population origins resolved correctly (0.16-0.44 mi walk, 5.5-15 min headway). Real performance defect found and fixed (per-stop OSMnx node-snapping against 3,214 stops did not scale to the 277k-node walk graph) via batched snapping + a straight-line pre-filter — DEC-047. 14 new unit tests, all passing. `method="scheduled_transit_access_proxy"` and the exact service window are always carried, per RISK-021 — never presented as real-time or door-to-door.
- [x] E2SFCA implementation where capacity proxies exist, documented assumptions. Implemented: `pipelines/src/scc_health_pipeline/analytics/e2sfca.py` (pure Gaussian-decay Step-1/Step-2 math, 11 unit tests against hand-calculated examples) + wired into `run_access_metrics_pipeline.py`. Real HCAI licensed-bed counts used as capacity for all 15 hospitals (`capacity_type="real_capacity"`); a facility-count proxy (`capacity=1`, `capacity_type="count_proxy"`) used for all clinics — the two are never mixed within a category (audited). Live result: 4,692 `analytics.e2sfca_accessibility` rows (1,173 origins x 2 modes x 2 categories), all non-negative/non-null, walk catchment 2.0mi/sigma 1.0mi, drive catchment 15.0mi/sigma 7.5mi (disclosed assumptions, not this project's own invention). 9 live audits pass (`audits/access_metrics_audits.py`).
- [x] OR-Tools mobile-clinic/site-placement optimizer: solver status, objective, selected sites, reach, overlap, alternatives, sensitivity. Extended `pipelines/src/scc_health_pipeline/optimization/location_allocation.py`: demand now carries real population-weighted block-group origins (`DemandPoint.block_group_geoid`); coverage distance is pluggable (`distance_fn` and/or a `precomputed_distances` network-distance lookup take priority over the straight-line default, with the result's `method` field always reflecting which was actually used); candidate sites carry an explicit `site_type` (`transit_hub` for real VTA stops, `abstract_analytical` for hypothetical analytical points, e.g. a population-weighted demand center — never presented as a real deployment site, per RISK-022). Backward compatible: the existing `run_analytics_pipeline.py` mobile-clinic scenario call and all 6 original tests pass unchanged. 8 new tests added (population-weighted demand, custom distance function, precomputed distance matrix, a genuinely infeasible equity constraint returning a typed `INFEASIBLE` result, determinism, site-ID provenance, abstract-site labeling, banned-phrase check on assumptions text).
- [x] Resource-gap analysis: where estimated health need and measured resource access overlap, and which overlaps are stable vs. assumption-sensitive. Implemented: `pipelines/src/scc_health_pipeline/analytics/resource_gap.py` — county-relative tercile classification (`priority_gap`/`need_met`/`low_priority`/`well_served`) over any (need_percentile, access_percentile) pair, explicitly an association/overlap label, never a causal claim; `assess_gap_stability()` compares classifications across methodological variants (e.g. walk vs. drive E2SFCA) to flag which geographies' classification is stable vs. assumption-sensitive. 11 unit tests against hand-calculated examples, all passing. Computed on demand by the API (below) rather than a separate batch table, since the classification is cheap to compute from two already-materialized score columns (DEC-050).
- [x] Access Lab API (`apps/api/src/scc_health_api/routes/access.py`, `/api/v1/access/*`): `GET /facilities` (+ category filter), `GET /facilities/{id}` (+ source lineage), `GET /network/{block_group_geoid}` (walk+drive x hospital+clinic), `GET /transit/{block_group_geoid}`, `GET /e2sfca` (+ mode/category filters), `GET /gaps` (+ mode/category filters), `GET /optimize/scenarios` (the 6-scenario precomputed sensitivity sweep). Deliberately does NOT import `scc_health_pipeline.optimization.*` or run OR-Tools live in the API (DEC-051, preserving DEC-022's established dependency boundary) — `services/resource_gap.py` is a small dependency-free local copy of the classifier, separately unit-tested against the same hand-calculated examples as the pipeline copy. 16 new integration/unit tests (`test_access_routes.py`, `test_resource_gap_service.py`), all passing live against the real warehouse. Existing Phase 4 `/api/v1/optimization/runs` test updated for the expanded 3->6 scenario count.
- [x] Access Lab UI: resource browser, travel-mode selector, mobile-clinic optimizer, accessible map alternative. AC-ref §13 Access Lab. Implemented at `/access-lab` (`apps/web/app/access-lab/`): tract search (reuses Explore's `SearchPanel`/`SelectedGeography`, URL-state-driven), a walk/driving `SegmentedControl` mode selector, and 4 tabs (Access summary, Resource browser, Resource gaps, Mobile-service scenarios). Access summary shows real network distance/duration per category plus scheduled-transit access, explicitly disclosing it describes the tract's largest-population real block group (never an averaged/fabricated point). Resource browser is a sortable, keyboard-accessible `DataTable` with category filter and per-facility source/dedup/coordinate-quality badges -- the required accessible alternative to a resource map; a full custom map layer was scoped out this session (documented below) in favor of a genuinely complete, tested table view. Resource gaps shows the county-wide 4-way classification distribution plus the selected tract's own percentiles (with required visible numeric labels alongside `PercentileBar`, not bars alone). Mobile-service scenarios shows the 6 precomputed sensitivity runs with expandable assumptions, including the real `INFEASIBLE` result shown as "No solution satisfies these constraints," never an error. Nav item flipped from `coming_soon` to `available` (`nav-items.ts`). New plain-language label helpers added to `lib/labels.ts` (`categoryLabel`, `methodLabel`, `serviceLevelLabel`, `capacityTypeLabel`, `gapClassificationLabel`) per the UI content standard -- no raw method/category/classification string is ever rendered directly. Verified live: `pnpm typecheck`/`lint`/`build` all clean; 39/39 existing unit tests still pass; 14 new e2e tests (`e2e/access-lab-core.spec.ts`) pass on both desktop and mobile viewports; 5 new axe accessibility scans (`e2e/accessibility.spec.ts`) pass with zero serious/critical violations; full existing e2e suite (73 tests) re-verified with zero regressions (one pre-existing test, `nav-coming-soon.spec.ts`, updated to remove Access Lab from its coming-soon route list). **Scope note:** no custom MapLibre facility-marker layer was built this session (a real, non-trivial additional feature) -- the accessible table satisfies the "resource browser ... accessible map alternative" requirement on its own per docs/01 §5.9's "everything on the map must be available in a table" rule, but a visual map view remains a legitimate future enhancement, not a regression.

**Gate 6 evidence required:** routing results pass sampled manual checks; optimization outputs reproducible and constraint-satisfying; UI distinguishes observed/modeled/scenario data; no exact health-benefit or cost-savings claim without a validated causal model.

**Gate 6 evidence:** All 7 items above implemented and live-verified against real data (no synthetic/mock inputs at any stage). Real network routing sampled and manually sanity-checked (implied walking/driving speeds computed and confirmed plausible; a real vehicle-speed-imputation bug on the walk graph was caught this way and fixed). Optimizer outputs are deterministic (unit-tested) and constraint-satisfying, including a genuinely INFEASIBLE scenario surfaced transparently rather than hidden or silently relaxed. UI distinguishes observed (facility locations, GTFS schedule)/modeled (network distance, E2SFCA, gap classification)/hypothetical (abstract-analytical optimizer sites, mobile-service scenarios) throughout, via consistent plain-language labeling (`lib/labels.ts`) and explicit "modeled estimate"/"not a decided plan" framing on every relevant page section. No exact health-benefit or cost-savings claim appears anywhere in the optimizer or E2SFCA output — verified by an automated banned-phrase test (`test_assumptions_never_claim_people_served_or_health_outcomes`) and manual review of every UI string. Final verification: `make lint`/`typecheck`/`test`/`audit`/`build` all pass; full e2e suite (146 tests, 2 honest skips, 0 failures) across desktop and mobile viewports; 5 new axe accessibility scans with zero serious/critical violations. One real hygiene fix found and applied before commit: `cache/` (a 209MB untracked raw-download cache directory) was missing from `.gitignore` and has been added. Full 22-item completion report delivered to the user at Phase 6 closeout, per the phase kickoff instruction. **Not proceeding to Phase 7 without the user's review.**

---

## Phase 6.5 — Geography search UX (city/ZIP/district-first search, city drill-down) — CLOSED

A UX improvement discovered during manual review before starting Phase 7: users should never need to know census tract IDs to find a place.

- [x] Ranked geography search across every native type (place, ZCTA, supervisor district, tract), tracts deprioritized (never removed) so a city/ZIP/district query is never crowded out. New ZCTA search support. Real bug found and fixed: an early draft's SQL pre-filter silently dropped queries matching only a Python-synthesized candidate string (e.g. "district 3"). DEC-052.
- [x] Tract-to-place spatial assignment (`geo.tract_place_assignment`), using the same audited majority-land-area-overlap method as the existing tract-to-supervisor-district assignment, not a lighter-weight point-in-polygon check -- consistent methodology across both relationships. 4 new geography audits, all passing. Live result: 408/408 tracts assigned, 106 disclosed as boundary-crossing (<95% majority share). DEC-053.
- [x] City and supervisor-district profiles show a real highest-concern-tracts drill-down (`GET /api/v1/geographies/place/{id}/top-concern-tracts` and the equivalent `/supervisor_district/{n}/top-concern-tracts`), letting a user go from "found the city" to "selected a specific scored tract" without needing to already know a tract number. Empty list (never fabricated tracts) when no scenario is active.
- [x] Access Lab's non-tract-selection guidance replaced with the same real drill-down (`city-drill-down.tsx`) for place/district selections, reusing the canonical tract IDs the drill-down returns; ZCTA/county selections (no drill-down data available) keep the plain guidance message.
- [x] Real, systematic display-name bug found and fixed (DEC-054): `SelectedGeography.displayName` is only accurate for the single render right after an in-app search click -- every selection is actually re-derived from URL params, which have no name, so the Explore map's outline caption and the new Access Lab drill-down both showed a raw place GEOID (e.g. "0668000") instead of "San Jose city" on essentially every selection, not just shared links. Fixed by resolving the real name from the same profile endpoints `PlaceDetail`/`DistrictDetail` already call. Verified live across reload, browser back, and browser forward.
- [x] SelectedGeography model and canonical selection entry point preserved and extended (new `"drill_down"` `SelectionSource`), not reinvented.
- [x] Demo warehouse snapshot (`data/demo/geography/`, `scripts/build_demo_geography_snapshot.py`, `run_demo_pipeline.py`) updated to include the new `tract_place_assignment` table so `make demo` and demo-mode tests stay in sync with `make data`.

**Gate 6.5 evidence:** `make lint`/`typecheck`/`test`/`audit`/`build` all pass. Backend: 314 pytest (up from 301), 0 failures. Frontend: 39 vitest unit tests, 0 failures. e2e: 77 passed / 1 honest skip on both desktop and mobile viewports (up from 74, with 2 new Phase 6.5 regression tests plus fixes to 2 pre-existing tests whose selectors became ambiguous due to genuinely new UI content, not app defects). Accessibility: 16 axe scans (up from 14), zero serious/critical violations, including new scans of the city-selected drill-down states in both Explore and Access Lab. Live browser verification covered: Sunnyvale/San Jose in Explore, Sunnyvale in Access Lab (including a full drill-down click through to a real 11-character tract GEOID), District 3, ZIP 94086, a full tract GEOID, and page reload / browser back / browser forward -- the resolved city/district name persisted correctly in every case, with the raw GEOID appearing only in URLs and canonical identifiers, never in place of a human-readable name.

---

## Phase 7 — Prioritize, Utilization, Validate — CLOSED

Expanded scope from the original spec pack per an explicit Phase 7 kickoff instruction: three full production pages (Prioritize, Utilization, Validate), not only a Utilization Lab.

- [x] HCAI normalization at native geography preserved from Phase 3 (`utilization.hcai_ed_patient_county`/`hcai_ed_facility_profile`/`hcai_patient_origin`) — verified current, no re-fetch needed (retrieved 2026-07-13, `cached` status in `DATA_MANIFEST.json`). Suppression (`is_suppressed`) preserved as null, never zero, throughout the new analytics layer.
- [x] ZIP-to-tract ED-utilization allocation (`utilization/zip_to_tract_allocation.py`, `run_utilization_pipeline.py`), using the existing audited `geo.crosswalk_zip_tract` (Phase 2) — never a new or invented crosswalk. Every modeled row carries `method` and `crosswalk_quality`; observed and modeled tables kept structurally separate (`data_status`). DEC-055.
- [x] Real methodological artifact found and disclosed, not hidden: area-weighted allocation is unreliable for a small number of large, sparsely-populated tracts (one measured at 37,378 modeled ED visits per 1,000 residents, ~100x the true countywide rate) — fixed with a disclosed plausibility-ceiling `rate_reliability` flag (16 of 408 tracts), not a silent correction. DEC-056/RISK-027.
- [x] Criterion-validity check against modeled ED utilization, closing RISK-015 (open since Phase 4): real, non-tautological, moderate positive correlation (Spearman r 0.27-0.37) across all 8 scenarios, reusing the existing tautology guard and correlation-diagnostics module unchanged.
- [x] `environmental_burden_priority_v1` scenario added (real gap: no original scenario weighted environmental_burden above 0.20) — DEC-057. "Language access" deliberately left unavailable with a stated reason (no tract-level language-barrier metric exists) rather than faked with a relabeled generic weighting.
- [x] Prioritize page: 8 named scenarios + custom weighting (sliders, always renormalized to sum to 1.0), site/program constraints (reuses Access Lab's precomputed optimizer scenarios, DEC-060), ranked results with uncertainty/stability where available, inline domain-contribution explainability + deep link to Explore's full evidence drawer, scenario comparison, CSV export, and a printable/downloadable decision memo with methodology/limitations/sources sections.
- [x] Utilization page: facility view (real payer/disposition/language breakdowns), geographic view (observed ZIP table + modeled tract table, kept visually distinct, reliability-flagged), trends-over-time (real 2008-2024 county series, 4 breakdowns), capacity-vs-demand shown as a factual comparison (never "occupancy"), a client-computed high-modeled-use flag.
- [x] Validate page: data coverage (summarizes and links to the existing Data page rather than duplicating it), scoring methods (plain-language 4-step explanation + real metric registry + scenario weight table), uncertainty & sensitivity (per-scenario stability-label distribution + preset-weighting rank correlations), validation (both convergent-vs-SVI and criterion-vs-ED-utilization correlations, tautology guard status), known limitations (9 categories), reproducibility (scenario weight hashes, Monte Carlo/sensitivity seeds, recent pipeline build history, persisted real audit status).
- [x] Audit results persisted to `meta.audit_runs` (DEC-059) so Validate's audit-status endpoint reads real, current `make audit` results without the API importing the pipeline package (DEC-022 boundary preserved).
- [x] Custom-weighting aggregation duplicated as a small, dependency-isolated, separately-tested module in the API (DEC-058, extending the DEC-022/DEC-051 pattern) — verified live to reproduce the "Balanced overview" named scenario's exact ranking when given identical weights.

**Gate 7 evidence:** `make lint`/`typecheck`/`test`/`audit`/`build` all pass. Backend: 368 pytest (up from 314), 0 failures, including 8 new suites (`test_zip_to_tract_allocation`, `test_custom_scenario_scoring`, `test_utilization_routes`, `test_prioritize_routes`, `test_validate_routes`) and a new pipeline audit suite (`utilization_audits.py`, 32 checks). `make audit`: 258 checks across 8 suites, all passing, including a new suite closing RISK-015. Frontend: 50 vitest unit tests (up from 39). e2e: 240 passed / 2 honest pre-existing skips on both desktop and mobile viewports (up from 77), including 3 new spec files (`prioritize-core`, `utilization-core`, `validate-core`) and extended `accessibility.spec.ts`/`responsive.spec.ts` coverage. Accessibility: zero serious/critical violations across every tab of all three new pages on both viewports; one real WCAG issue found and fixed (a horizontally-scrollable table with no focusable content, missing `tabIndex`/`role="region"`) and one real heading-order issue found and fixed (h3 skipping h2 under each page's h1). Live browser verification covered every tab of all three pages, custom-weighting slider rebalancing, scenario comparison, CSV/memo export, and the low-reliability tract flag rendering correctly for the one live outlier tract.

---

## Phase 8 — Advocate workspace, Document Intelligence, optional Copilot

Scope expanded from the original spec pack per an explicit kickoff instruction into a complete advocacy/meeting-preparation workspace: geography/issue/document-based workspace entry, evidence review, six output types, cross-page integration, and a two-mode Copilot. Full detail in `DECISIONS.md` DEC-061 through DEC-065, `RISK_REGISTER.md` RISK-030 through RISK-032.

- [x] Deterministic advocacy workspace: evidence selection/reordering, templated brief/memo/staff-questions/public-comment/geography-profile/source-appendix generation, zero-key. Evidence: `advocacy_generation.py`, `apps/api/tests/test_advocacy_generation.py` (11 tests), `e2e/advocate-core.spec.ts` (9 tests, all passing).
- [x] Document ingestion: PDF/DOCX/TXT/Markdown, PHI warning + acknowledgement gate, page/section-cited extraction, prompt-injection detection/isolation, deletion controls. Evidence: `document_intelligence.py`, `apps/api/tests/test_document_intelligence.py` (28 tests), `apps/api/tests/test_documents_routes.py` (7 tests), `e2e/advocate-document.spec.ts` (5 tests, all passing).
- [x] Structured agenda-item/organization/dates/financial-amount/geography/topic extraction, decimal and whole-dollar amounts both parsed correctly. Evidence: `test_document_intelligence.py` structure-detection tests.
- [x] Optional Copilot: `LLMProvider` provider abstraction (`copilot_provider.py`), `ANTHROPIC_API_KEY`-gated `AnthropicProvider` grounded mode sharing generation logic with the deterministic `DeterministicProvider` (DEC-063), post-generation citation validation discarding any unsupported evidence_id (DEC-064). Evidence: `apps/api/tests/test_copilot_provider.py` (8 tests), `apps/api/tests/test_copilot_routes.py` (7 tests, incl. no-key-present and `use_llm=False`-with-key-present deterministic-mode confirmation), `e2e/copilot-core.spec.ts` (5 tests, all passing).
- [~] Golden evaluation set (≥50 questions) and adversarial red-team pass against a live-configured model — **not run this phase**; recorded as an open item for any deployment that enables AI-assisted mode (RISK-032, `docs/architecture/phase9-production-requirements.md` §4). Deterministic mode (the default, zero-config path) is fully covered by the test suites above.
- [x] Prompt-injection adversarial test suite passing (zero tolerance for compliance with injected instructions): 5 parametrized adversarial phrasings in `test_document_intelligence.py`, `_validate_citations()` unit-proven to discard any AI-claimed citation to evidence it wasn't given (`test_copilot_provider.py`), `e2e/advocate-document.spec.ts` "a document with instruction-like text is flagged, never followed."
- [ ] Granicus/IQM2 connector spike (DEC-010) — not attempted this phase; out of the expanded Phase 8 scope actually kicked off (document upload from a user's own local file covers the equivalent user need without a live external-system integration).

**Gate 8 evidence:** `make lint`/`typecheck`/`audit`/`build` all pass. Backend: 437 pytest (up from 368), 0 failures, including 6 new Phase 8 test files (`test_advocacy_generation`, `test_advocate_routes`, `test_copilot_provider`, `test_copilot_routes`, `test_document_intelligence`, `test_documents_routes`). Frontend: 66 vitest (up from 50), 0 failures, including a new `workspace-storage.test.ts` (16 tests, `fake-indexeddb`). e2e: 316 passed / 2 honest pre-existing skips on both desktop and mobile viewports (up from 240), including 4 new spec files (`advocate-core`, `advocate-cross-page`, `advocate-document`, `copilot-core`) and extended `accessibility.spec.ts`/`responsive.spec.ts`/`nav-coming-soon.spec.ts` coverage. Accessibility: zero serious/critical violations across Advocate (initial, evidence-selected+brief-generated, document-upload tab) and Copilot (initial and after an ask), both viewports. A real horizontal-overflow bug was found live at 390px on Copilot (a long sentence rendered inside a pill-shaped `Badge` component, which is `whitespace-nowrap` by design) and fixed by moving the explanatory text outside the badge. Deterministic mode completes every core advocacy workflow with zero API key; AI-assisted responses (when a key is configured) only ever cite evidence they were actually given; uploaded-document text cannot alter application or model behavior (structural isolation, not just pattern-matching — see `docs/methods/document-intelligence.md` §5); no PHI is accepted or persisted (explicit acknowledgment gate; findings-only retention, never raw file bytes).

---

## Phase 9 — Reporting, export, sharing

Most export scope was already delivered ahead of schedule in Phase 7 (decision memo, CSV) and Phase 8 (6 Advocate output types, print-to-PDF, CSV, source/limitation appendix) — see those phases' own sections. This session's actual Phase 9 kickoff explicitly redirected scope to **production release-candidate readiness** (mapping most closely to the original spec's Phase 10, plus new production-deployment scope the original spec pack didn't anticipate at all) rather than the remaining original Phase 9 items below. Those remaining items (content lints, shareable URLs) are honestly left unchecked, not silently dropped.

- [x] Export types generated and inspected. **Phase 7/8 evidence:** one-page brief, detailed memo, staff questions, public comment, geography profile, source/limitation appendix (Advocate, Phase 8); decision memo, CSV (Prioritize, Phase 7). GeoJSON export and a dedicated "intervention scenario brief" type were not built as separately-named exports; their content is covered by the existing types above.
- [x] Every export includes title/scope/date/geography/values+units/source+vintage/uncertainty/limitations/reproducibility ID. **Phase 8 evidence:** every Advocate output includes a SHA-256 configuration hash, generated date, sources, and a non-causal disclaimer (`advocacy_generation.py`).
- [ ] Shareable URLs restore analytical state exactly. **Not done.** Advocate/Copilot state lives in browser-local IndexedDB (DEC-066), not URL-encoded; Explore/Prioritize do restore scenario/tract selection from URL params (Phase 5/6.5), but this is not a completed cross-cutting guarantee.
- [ ] Automated content lints (causal-language/missing-citation/percentile-confusion/suppressed-as-zero detectors). **Not done** — every individual page/output has manual, tested non-causal framing and citation requirements (see Phase 4/7/8 evidence throughout this file), but no standalone automated lint tool scans for regressions in these properties. A real gap worth closing in a future phase.

**Gate 9: partially evidenced.** Export rendering/accessibility/value-correctness is covered by Phase 7/8's own test suites; shareable-URL restoration and automated content lints remain open.

---

## Phase 9 (kickoff-redirected) — Production release candidate

The actual Phase 9 kickoff instruction explicitly redirected this phase's scope to making the platform "a rigorously tested, secure, observable, maintainable, deployment-ready production release candidate," covering most of the original spec's Phase 10 items below plus real production-deployment work (architecture decision, CI/CD, data-artifact publishing, deployment guide) the original spec pack never scoped. Full detail in `DECISIONS.md` DEC-066 through DEC-069, `RISK_REGISTER.md` RISK-033 through RISK-035.

- [x] **Production architecture decided and documented.** Vercel (frontend) + Render (backend) + GitHub Releases (data artifact); anonymous browser-local workspaces; AI-assisted Copilot left off in production. DEC-066.
- [x] **Backend production hardening.** Environment-driven CORS/TrustedHost (previously hardcoded to `localhost`), security headers, structured JSON request logging with request IDs, a `/api/v1/ready` readiness endpoint distinct from `/health`, startup validation that refuses to run in `production` environment without a connected live warehouse, per-IP rate limiting on the two genuinely expensive routes (document analysis, Copilot ask).
- [x] **Frontend production hardening.** Route-level and root error boundaries (`error.tsx`/`global-error.tsx`, previously nonexistent -- an unhandled render error had no branded fallback), a custom 404 page, a generated favicon (previously nonexistent), confirmed zero secret leakage into the client bundle (live-verified via a build-output grep), confirmed the existing per-query error-state pattern already gracefully degrades when the backend is unreachable (verified live by stopping the API and reloading).
- [x] **Production data artifact pipeline.** `scripts/build_production_manifest.py` (introspects the live warehouse, fails loudly on any missing schema), `scripts/publish_data_artifact.py` (packages + publishes as a GitHub Release), `scripts/fetch_data_artifact.py` (downloads + SHA-256-verifies on the deployment side, reads paths from the same `Settings` object the API uses -- DEC-067) -- all three live-run and verified against the real local warehouse (59 tables, 670,291 rows) this session. `make export-demo` given a real implementation (previously a stub).
- [x] **CI/CD.** Fixed the pre-existing `ci.yml`'s `uv sync` → `uv sync --all-packages` gotcha; added a required `security-audit` job (`pip-audit` + `pnpm audit`) and an `e2e` job; added `.github/workflows/scheduled-refresh.yml` (build-validate-publish data refresh) and `.github/workflows/deploy.yml` (deploy-hook trigger + real smoke test against live URLs). Every `uses:` action pinned to a verified commit SHA (DEC-068). **Not exercised on a real GitHub Actions runner or real cloud deployment this session** (RISK-033) -- every constituent command was independently verified locally instead.
- [x] **Dependency/supply-chain audit.** `docs/security/dependency-audit.md` -- 0 findings in `pip-audit`; 1 moderate `pnpm audit` finding found and fixed (a `pnpm-workspace.yaml` override for a transitive PostCSS XSS advisory, GHSA-qx2v-qp2m-jg93).
- [x] **Observability.** Sentry wired for both API (`sentry-sdk`) and web (`@sentry/nextjs`, via `instrumentation.ts`/`instrumentation-client.ts`), genuinely no-op when unset (live-verified: server starts and serves 200 both with and without `SENTRY_DSN` configured).
- [x] **AI production-readiness evaluation tooling.** `scripts/copilot_golden_eval.py` (5 cases + the platform-side citation validator, all passing in deterministic mode this session) and `docs/security/ai-production-readiness.md` -- AI-assisted mode deliberately not enabled in production this release (RISK-032, DEC-066).
- [x] **Repository audit.** `vitest-axe`/`axe-core` (genuinely unused direct dependencies) removed; dead `coming-soon.tsx` component removed (all 9 nav destinations have been real since Phase 8); a duplicate accessibility test removed; two live, real user-facing bugs found and fixed (the homepage footer's "Accessibility"/"Privacy" links both silently pointed at `/validate`, and "Contact / report an issue" linked to Anthropic's own `claude-code` repository instead of this project's -- DEC-069); zero stale TODO/FIXME/HACK comments found; zero broken internal markdown links found; two genuine "Phase N" leaks into user-facing description text found and fixed (Validate and Access Lab pages).
- [x] **Full documentation set.** Root `README.md` (previously nonexistent), `docs/deployment/production-deployment-guide.md`, `docs/deployment/rollback-guide.md`, `docs/deployment/environment-variables.md`, `docs/deployment/api-operations.md`, `docs/observability/runbook.md`, `docs/data/refresh-runbook.md`, `docs/security/INCIDENT_RESPONSE.md`, `docs/security/ai-production-readiness.md`, `docs/security/dependency-audit.md`, `docs/release/release-checklist.md`.
- [ ] **Performance budgets measured against `PLAN.md` §19 targets.** Not done this phase -- out of the scope actually kicked off (which prioritized deployability/security/observability over performance profiling); a real Phase 10+ item.
- [x] **Rate limiting, CORS, upload safety verified with tests.** `apps/api/tests/test_rate_limit.py` (7 tests), `apps/api/tests/test_system_routes.py`'s CORS-allowlist test, unchanged Phase 8 upload-safety tests re-verified passing.
- [ ] **Full WCAG 2.2 AA manual audit (screen-reader/zoom-200%/reduced-motion).** Automated axe-core coverage (0 serious/critical violations across every page, including the 2 new Phase 9 pages) re-verified this phase; the manual screen-reader/zoom/reduced-motion passes remain the recurring, disclosed manual-review item (`docs/design/manual-visual-review-checklist.md`), not newly completed this phase.

**Gate 9 (redirected) evidence:** see the Phase 9 completion report for full test/audit/build results. `make lint`/`typecheck`/`audit`/`build` all pass; full local test suite (backend + frontend + Playwright) passes; every new script independently verified with a real local run, not just written and assumed to work.

---

## Phase 9 — Pre-deployment correction pass

A verified-blocker correction pass, run before the repository owner performed the real credentialed cloud provisioning -- this repository stays **private**, which the original Phase 9 pass's data-artifact pipeline hadn't accounted for. Full detail in `DECISIONS.md` DEC-070/DEC-071, `RISK_REGISTER.md` RISK-036.

- [x] **Private GitHub Release artifact support.** `scripts/fetch_data_artifact.py` rewritten to authenticate against the private repository via `DATA_ARTIFACT_GITHUB_TOKEN` and the GitHub REST API (release lookup by exact tag or `latest`, authenticated asset-download endpoint with automatic redirect-header-stripping to a different host), with a clean fallback to unauthenticated `browser_download_url` requests for a genuinely public repo. 18 new mocked tests (`scripts/tests/test_fetch_data_artifact.py`) -- authenticated/public paths, `latest`/exact-tag resolution, every documented failure mode, atomic preservation of a known-good warehouse, and token-redaction. DEC-070.
- [x] **Render persistent-disk timing corrected.** Data-artifact fetch moved from the (incorrect) build step to a new runtime start script (`scripts/render_start.sh`) that fetches/verifies the artifact, falls back to an existing warehouse if the fetch fails (refusing to start only if truly nothing usable exists), then `exec`s uvicorn. A `render.yaml` Blueprint encodes the corrected topology with every secret `sync: false`. Paid-plan requirement for a persistent disk verified against Render's own documentation, not assumed. DEC-071.
- [x] **Automatic data-refresh delivery.** `scheduled-refresh.yml` now triggers the Render deploy hook after a successful publish and polls `/api/v1/version` for up to 10 minutes until production reports the new `build_id`, failing loudly on timeout -- publishing a release is no longer disconnected from actually delivering it. Production defaults to `DATA_ARTIFACT_RELEASE_TAG=latest` so this requires no separate "update the pinned tag" step; a specific historical tag remains supported for rollback.
- [x] **CI private-repository support.** `ci.yml`'s release-listing request is now authenticated with `github.token`; the fetch step passes it through as `DATA_ARTIFACT_GITHUB_TOKEN`; a genuine API failure (401/403/5xx) now fails the job loudly via `curl -sf`, distinct from the honest "no release published yet" first-run skip case; added an explicit commit-verification step.
- [x] **Deploy workflow hardening.** Added `workflow_dispatch` (with the job-level `if:` condition corrected to actually run for it, not just `workflow_run`); a dedicated configuration-check step computes secret/variable presence once via job outputs (rather than scattering re-declared env blocks) and **fails the job loudly** if a deploy hook is configured with no matching production-URL variable, rather than silently deploying without being able to verify the result; checks out the exact `workflow_run.head_sha` that passed CI, not an unrelated newer `main` HEAD; replaced the fixed 90-second sleep with bounded polling (backend `/api/v1/ready` + `/api/v1/version`, frontend HTTP response, ~5-minute timeout each).
- [x] **Vercel monorepo configuration verified, not assumed.** A real, clean `git clone` + `pnpm install --frozen-lockfile` from the repo root + `next build` from `apps/web` (exactly matching Vercel's Root Directory behavior) confirmed the workspace-linked `@scc-health/ui` package resolves and all 14 routes build correctly. Confirmed via a full `process.env` grep that `NEXT_PUBLIC_API_BASE_URL` is genuinely the only required frontend production variable. Confirmed no `vercel.json` is needed (every requirement is dashboard-configurable).
- [x] **Documentation rewritten to match the corrected implementation.** `docs/deployment/production-deployment-guide.md` (full rewrite -- exact token-creation steps, corrected build/start commands, Vercel settings, initial-release sequence), `environment-variables.md` (added `DATA_ARTIFACT_GITHUB_TOKEN` + a 401/403/404/SHA-mismatch troubleshooting table), `rollback-guide.md` (corrected build-time→runtime-start language, added the `latest`-vs-pinned-tag rollback mechanism), `docs/data/refresh-runbook.md` (added the "deliver" step to build-validate-publish), `docs/observability/runbook.md` (added the deliver-step failure mode and explicit token-redaction note).
- [x] **Workflow syntax validated with a real parser.** `actionlint` (installed via Homebrew this session) -- 0 errors across all three workflow files, not just a bare YAML parse check.

**Gate (correction pass) evidence:** see the completion report for full test/audit/build results. `make lint`/`typecheck`/`test`/`audit`/`build` all pass; `actionlint` clean; 18 new mocked tests for the artifact-download logic, all passing; a local end-to-end simulation (mocked authenticated private-release resolution → atomic download → SHA validation → API `/api/v1/ready`/`/api/v1/version` succeed) run this session.

---

## Phase 10 — Performance, accessibility, security, operational hardening

Most of this phase's original scope was delivered under the redirected Phase 9 above (security hardening, dependency/secret scanning, rate limiting, CORS, upload safety, incident response doc, source refresh/rollback). Remaining open items:

- [ ] Performance budgets measured against `PLAN.md` §19 targets and recorded (not assumed).
- [x] axe automated a11y audit across all primary pages, including the 2 new Phase 9 pages (Privacy, Accessibility) -- 0 serious/critical violations, live-verified this phase.
- [ ] Manual keyboard/screen-reader/zoom-200%/reduced-motion passes across all primary pages -- remains a disclosed, recurring manual-review item, not automatable.
- [x] `docs/security/INCIDENT_RESPONSE.md` completed this phase. (`docs/security/THREAT_MODEL.md` as a separate STRIDE document was not created; its content is distributed across `docs/09_SECURITY_PRIVACY_GOVERNANCE.md`'s existing "Application threat model" section and this phase's `docs/security/dependency-audit.md`/`docs/security/ai-production-readiness.md`.)
- [x] Dependency/secret scanning in CI; no unresolved high-severity findings without documented mitigation. `docs/security/dependency-audit.md`, this phase.
- [x] Rate limiting, CORS, upload safety verified with tests, this phase. (CSP was evaluated and deliberately not added to the API, which serves JSON not HTML -- CSP is the frontend/Vercel's responsibility; see `docs/deployment/api-operations.md`.)
- [x] Source refresh/rollback tested: `docs/data/refresh-runbook.md`'s build-validate-publish sequence ensures a failed `make data`/`make audit` never overwrites a previously published data artifact -- verified by design (each script's own fail-loud exit-code behavior, live-tested this phase) though not yet exercised against a real prior deployment (RISK-033).

**Gate 10: partially evidenced.** Security/dependency/rate-limiting/refresh-rollback items are complete with this-session evidence; performance-budget measurement and the manual accessibility passes remain open.

---

## Phase 11 — Adversarial product review and final delivery

- [ ] Ten adversarial role reviews completed (epidemiologist, health-equity researcher, GIS analyst, non-technical commissioner, accessibility tester, privacy/security reviewer, community advocate, data engineer, statistician, product designer) — five strongest objections each, severity classified, high/feasible-medium fixed.
- [ ] Clean-state run of `make bootstrap && make data && make demo && make test && make audit && make export-demo` — all pass or fail only for clearly identified, non-fabricated reasons.
- [ ] Every required page/workflow inspected in-browser; Playwright + axe suites run in full.
- [ ] `DELIVERY_REPORT.md` completed: architecture summary, setup commands, source status, build results, method summary, validation results, test results, accessibility results, performance results, screenshots, known limitations, unresolved risks, deployment instructions, demo script, full acceptance-criterion → evidence table.
- [ ] `MODEL_CARD.md`, `DATA_DICTIONARY.md`, `DATA_MANIFEST.json`, `RISK_REGISTER.md`, `DECISIONS.md`, `CHANGELOG.md` finalized.

**Gate 11 (final definition of done):** acceptance criteria have evidence, not assertions; no all-null/placeholder production fields; every score explainable and uncertainty-aware; independent validation present and honestly interpreted; major workflows intuitive and accessible; copilot grounded or abstains; exports preserve evidence and limitations; clean-room reproducibility demonstrated; delivery report lists remaining weaknesses plainly.

---

## Health-equity UX redesign (branch `ux/health-equity-redesign`, not merged to `main`)

- [x] Research and audit phase (frontend architecture, live multi-viewport browser review, API-schema inspection, Overview "7"/"16" root-cause trace) — `docs/design/health-equity-ux-redesign.md` §3/§4.
- [x] Redesign plan document (`docs/design/health-equity-ux-redesign.md`), 12 sections, written before implementation.
- [x] Commit 1 — design tokens (DEC-072 concern gradient) + 11 new shared `packages/ui` components, unit-tested in isolation.
- [x] Commit 2 — Overview 7-of-7 metric fix (regression-tested) + Explore map recolor, mobile search/map reorder, GuidedNextStep.
- [x] Commit 3 — Prioritize top-25 default, Access Lab GlossaryTerm, Utilization/DataTable scroll-shadow affordance.
- [x] Commit 4 — Validate MetricCard migration, Advocate data-status tooltip, Copilot BackendWakeState, Data scroll-shadow.
- [x] Commit 5 — full a11y/responsive/unit/e2e regression pass + real WCAG-contrast/colorblind-simulation check + `docs/design/health-equity-ux-visual-review.md`.

**Gate (this branch): PASS**, evidenced in `docs/design/health-equity-ux-visual-review.md` — 85/85 unit tests, 25/25 axe checks, 161+221 e2e tests across desktop/mobile Playwright projects, zero new dependencies, zero hardcoded values introduced. One pre-existing (not introduced) defect disclosed: Access Lab's tab row clips at ≤390px. Branch not pushed, not merged, not deployed.

### Second pass — Explore health-equity comprehension, driver explanation, mobile bottom sheet

- [x] Research phase: reference-product methodology review (Tree Equity Score, HPI, Health Equity Tracker, County Health Rankings), 11-item live comprehension audit, API/data-model availability inventory — `docs/design/explore-health-equity-research.md`.
- [x] Backend: `tract-boundaries` endpoint extended with 5 scenario-independent domain scores (DEC-073), tested.
- [x] Frontend fixes: contribution-based (not percentile-based) driver sorting, live-computed countywide-rank denominator (DEC-074); zero-extra-request map layer switcher (7 layers); redesigned hover card; non-modal Explore orientation state; desktop Health Equity Screening Profile (headline comparison, interpretation, domain breakdown, ranked driver list with disclosed Strong-driver threshold, "what this does not mean" disclosure); mobile collapsed-summary-bar + bottom-sheet pattern reusing the same profile content.
- [x] Two real defects found and fixed during live verification, not just written and assumed correct: Compare not closing the mobile sheet (stranding the comparison workflow behind a still-open modal) and a raw place GEOID showing in the mobile collapsed bar instead of a resolved name (DEC-075).
- [x] Full verification gate: frontend unit 98/98, backend pytest 192/192, full Playwright suite 425 passed/29 honestly-skipped/0 failed (clean run), axe 0 serious/critical violations (including 2 new mobile-specific scans), responsive suite passing at all 6 breakpoints, lint/typecheck clean (frontend and backend), production build clean, zero new runtime dependencies, zero new network requests from map-layer switching (live-verified).
- [x] `docs/design/explore-health-equity-visual-review.md` — real screenshots, the two defects found/fixed, and an investigated-and-ruled-out preview-pane tooling artifact (backend-unavailable state), documented rather than silently omitted.

**Gate (second pass): PASS.** Two commits on the same branch, not pushed, not merged, not deployed.

### Third pass — Product-wide health-equity UX consolidation and visual polish

- [x] Research phase: official reference-product review for interaction/hierarchy principles only (Tree Equity Score National Explorer, CA Healthy Places Index, Health Equity Tracker, County Health Rankings), current 10-item Explore problem inventory, target product narrative, desktop/mobile wireframes, terminology rules — `docs/design/health-equity-product-consolidation.md`.
- [x] Terminology consolidation: default scenario renamed "Health equity overview" (presentation-layer only, `scenario_id`/weights unchanged, DEC-076); domain display labels renamed centrally in `labels.ts`, cascading to Explore/Prioritize/Validate with no string duplication.
- [x] Explore rebuilt as a 2-surface map-dominant layout: ~380px sidebar + map filling the remaining width (~72% of content width at 1440px, up from ~26%); compact 2-row header; collision-aware quadrant-positioned hover inspector; minimal selected-tract map callout; "Reset view" control.
- [x] Selected-tract profile simplified: above-the-fold now geography → headline concern band → county comparison → always-visible non-causal disclaimer (DEC-077) → 5-domain summary → top-3 plain-language drivers; raw contributions, uncertainty, stability methodology, and full sources moved behind labeled, collapsed disclosures, not removed.
- [x] Mobile bottom sheet inherits the identical simplified hierarchy for free (same component tree) — no separate mobile-specific content work required.
- [x] Remaining pages (Overview, Prioritize, Access Lab, Utilization, Validate, Advocate, Copilot, Data) reframed with plain-language purpose sentences and pathway-oriented task framing, all existing routes/functionality preserved.
- [x] Two independent cold usability-review subagents run after implementation, given only screenshots + purpose + the 8 required comprehension questions; findings (not approval) drove two real fixes: a two-different-percentile-numbers trust problem (resolved by dropping the redundant map-UI number) and an ambiguous "near the county middle" comparison phrase.
- [x] One self-caught truthfulness-rule issue: the non-causal disclaimer became non-always-visible when moved behind a disclosure; caught via a failing test, fixed by adding a permanently visible headline line (DEC-077).
- [x] Full verification gate: frontend unit 98/98, frontend lint/typecheck clean, backend+pipeline+scripts pytest 470/470, backend ruff/mypy clean, production build clean (zero new dependencies), full Playwright suite (both desktop-chromium and mobile-chromium projects) **456 total, 426 passed, 30 skipped, 0 failed**, axe accessibility coverage across every route/state (part of the same suite), responsive suite passing at all 6 required breakpoints including the updated 1024px desktop-sidebar boundary, secret scan clean, oversized-file scan clean.
- [x] `docs/design/health-equity-product-visual-review.md` — screenshots inspected, live-interaction checks, every fix documented, e2e regressions found/fixed disclosed, one known tooling limitation (MCP browser synthetic hover events vs. real-Chromium Playwright) disclosed rather than silently worked around.

**Gate (third pass): PASS.** Five commits on the same branch (terminology core, Explore rebuild, remaining-pages terminology, e2e fixes, docs/screenshots), plus this governance-update commit. Not pushed, not merged, not deployed.

### Fourth pass — Final score, map-context, and product-intuitiveness pass

- [x] Scientific trace of the 0-100 composite score (formula, bounds, direction, scenario dependence,
      comparison universe, missing-data behavior, uncertainty, rank/percentile treatment, ties) completed
      and documented in `docs/methods/screening-score-interpretation.md` before any visual elevation (DEC-078).
- [x] Canonical `ScreeningScore` component (`packages/ui/src/ScreeningScore.tsx`) established as the single
      formatting/presentation path for the score, replacing 5 independently-rounded frontend call sites plus
      one backend service (DEC-079).
- [x] Score re-elevated as the dominant visual element of the selected-tract headline, reversing the third
      pass's deemphasis, per stakeholder feedback that a screening/prioritization tool needs one objective
      number (DEC-078). Non-causal disclaimer remains unconditionally visible.
- [x] Real map basemap added (OpenFreeMap, free/keyless) — the map previously had no basemap at all, not just
      hidden labels. City/road/water labels render above the choropleth via `beforeId` layer insertion;
      verified live at county, mid, and tract zoom (DEC-080).
- [x] A real React-Strict-Mode/remote-style-URL map-readiness bug found and fixed (`idle` + `isStyleLoaded()`
      as redundant signals alongside `load`).
- [x] Hover/selection interaction model redesigned after evaluating 3 alternatives: sidebar-docked "Quick
      preview" for the no-selection state (map stays fully unobscured); a shrunk `TinyHoverCallout` for
      hovering a different tract while one is already selected (never erases the open profile).
- [x] Top-3 driving factors gained a visual `PercentileBar` track, matching the domain-summary rows.
- [x] Score consistency applied across Prioritize (table + decision memo), Explore's tract-comparison panel,
      Advocate's backend evidence service, and Validate's methods panel.
- [x] Two real, independently-corroborated bugs found by 3 blind cold-subagent usability reviewers (screenshots
      only, no implementation context) and fixed: a concern-band/rounding mismatch (three tracts all showing
      "75/100" but two different band labels) and confusing "higher than 100% of tracts" ceiling phrasing
      (DEC-079).
- [x] Full verification gate: frontend lint/typecheck/98 unit tests, backend ruff/mypy/470 pytest, production
      build (zero new dependencies), full Playwright suite (both projects) **456 total, 426 passed, 30
      skipped, 0 failed**. One axe flake isolated and confirmed non-reproducible (3 clean re-runs) before
      being excluded.
- [x] `docs/design/final-score-map-and-intuitiveness-review.md` — every screenshot inspected, map/hover
      decisions with evaluated alternatives, score-consistency audit, all usability findings (fixed and
      disclosed), exact verification numbers, known limitations disclosed honestly.

**Gate (fourth pass): PASS.** Six commits on the same branch (canonical score + methods doc, map basemap +
hover/selection, headline elevation + factor visuals, score consistency across remaining surfaces, e2e/unit
test fixes, usability review + visual verification), plus this governance-update commit. Not pushed, not
merged, not deployed.

---

## Fifth pass: Advocate workspace comprehension, dashboard, and cross-page integration redesign

Triggered by stakeholder feedback that Advocate exposed internal/technical vocabulary (matched evidence,
evidence bundle, output type, Generate, Export/Import JSON, configuration hash) throughout its normal
interface and read as a single dense page rather than an understandable task.

- [x] Research: inspected the complete Advocate route/every child component, browser-local persistence,
      import/export, all 6 real output types, document upload/extraction, every cross-page "Use in
      Advocate" entry point, and every Advocate test — `docs/design/advocate-intuitive-workspace-
      research.md`.
- [x] Established a centralized plain-language terminology module (`apps/web/lib/advocacy-terms.ts`) and
      the additive `titleIsUserSet`/`projectGoal` schema fields (backward-compatible, safely defaulted).
- [x] Rebuilt Advocate as a 4-stage guided project dashboard (Project/Evidence/Draft/Review & share,
      `packages/ui/src/StepIndicator.tsx`) with freely-clickable step navigation, reusing all existing
      business-logic handlers unchanged (DEC-081).
- [x] Simplified evidence cards (plain-language theme grouping, include/remove controls, plain-language
      data-status labels/definitions), evidence selection UX, and the document-upload flow ("Find useful
      evidence in a document," plain no-match copy, non-technical injection warnings).
- [x] Redesigned output selection ("What do you want to create?"), draft creation (calm readiness
      checklist, deterministic-only framing), the draft/citations preview (document-style, "View sources
      and limitations" disclosure only where the draft body doesn't already include it), and backup/
      restore (moved into an unobtrusive "Project options" menu, real typed error path for a genuinely
      invalid file, DEC-083).
- [x] Unified the "Add to advocacy project" CTA and its plain-language arrival confirmation across every
      contributing page (Explore, Prioritize, Access Lab, Utilization); added a project picker when
      evidence is added to an existing multi-project state.
- [x] Full verification gate: frontend lint/typecheck/**103 unit tests** (2 new regression tests for a
      real field-healing bug, DEC-084); backend pytest **192/192** (advocacy/document-specific 54/54);
      full Advocate e2e suite (3 spec files, near-total rewrites for the new flow/terminology) passing on
      both `desktop-chromium` and `mobile-chromium`; live manual verification of the full place → evidence
      → draft → review flow, document upload (real match and real no-match cases), backup download/
      restore round-trip (including a corrupted-file case), project switching, and the mobile collapsed-
      summary-panel toggle.
- [x] Four real bugs found and fixed during live verification (not usability-review findings): an
      unhandled 4th backend `data_status` value (`"derived"`) rendering as a bare untranslated word
      (DEC-082); `getWorkspace`/`listWorkspaces` never healing a pre-existing record missing a newer
      schema field, which would have silently overwritten a legacy project's title forever (DEC-084, the
      most significant defect found this pass); the guided dashboard always resuming a returning project
      at the first stage regardless of progress already made (DEC-085); a cross-page handoff using a raw
      GEOID display name when a nicer name was already available in the same component (DEC-085).
- [x] Blind usability review (3 independent cold subagents) and visual-review doc —
      `docs/design/advocate-intuitive-workspace-visual-review.md`.
- [x] Commits (7), and the explicitly-authorized push to `origin/ux/health-equity-redesign` — commit
      `6c6ecad1348ae6d2330d712d87dbdf5bf51caed3`, pushed.

---

## Sixth pass: Advocate radical flow simplification (new branch `ux/advocate-flow-simplification`)

Triggered by direct real-world feedback on the fifth pass's dashboard-model Advocate ("Even I do not know
what to do on this page") — a release-blocking usability failure, not a terminology or styling issue. Full
detail: `docs/design/advocate-flow-simplification-visual-review.md`.

- [x] Replaced the permanent three-column dashboard with a linear, one-question-at-a-time guided flow —
      exactly 4 user-facing stages (Place/Evidence/Create/Review), never more than one dominant at once
      (DEC-086). Deleted 7 files whose UI is fully replaced; added 8 new ones.
- [x] Simplified place and focus selection (search-only Place step; a recommended/common/"see more" Focus
      step reframing the real backend scenarios in plain language).
- [x] Simplified evidence review (Selected → Added-from-page → Recommended → "See more" grouping, plain
      Include toggle) and the document-passage flow (real excerpt + page reference, honest no-match
      copy), integrated into the existing draft-generation notes pipeline via two purely-additive schema
      fields (`sourcePage`, `includedPassages`).
- [x] Simplified output selection and draft creation into a 4-question micro-wizard (output → audience →
      goal → ready) with a concise, only-populated-fields readiness summary.
- [x] Redesigned Review (unchanged document-style preview, clarified action row) and project options (a
      compact, collapsed-by-default menu near the title, not a permanent rail).
- [x] Cross-page handoff now lands directly on Evidence with a plain-language confirmation and a real,
      prefetched fact count, never the Place stage and never a re-prompted community selection.
- [x] Full backward-compatibility testing: 2 new regression tests confirm a project saved before this pass
      (missing both new schema fields entirely) still loads with safe defaults and every existing field
      intact.
- [x] Full verification gate: frontend lint/typecheck/**105 unit tests**; production build clean; backend
      pytest **193/193** (no backend changes this pass); full project-wide Playwright suite (not only
      Advocate specs) — 229 passed/6 skipped desktop-chromium, 211 passed/24 skipped mobile-chromium, 0
      failed; axe-core zero serious/critical violations on every Advocate stage; keyboard-only full flow;
      no horizontal overflow at 1440/1280/1024/768/390/375/320px; 200% zoom and `prefers-reduced-motion`
      both clean; secret scan and oversized-file scan clean.
- [x] Real bugs found and fixed through live interaction (DEC-087 and several smaller fixes): a redundant
      double-nested "View project details" disclosure requiring two clicks to see any content; a mobile
      horizontal-overflow bug in the new step indicator; a cross-page arrival screen claiming "0 facts"
      while the real count was still loading; a legacy project showing "Place, not started yet" despite
      having a real place and evidence; a document-only project's draft leaking the literal placeholder
      string "Selected geography."
- [x] 4 independent blind usability reviews (2 explicitly nontechnical personas) using the exact
      12-question protocol — `docs/design/advocate-flow-simplification-visual-review.md` §8. Two
      repeated, high-confidence findings fixed (a dead map-reference on Advocate's Place step; "Project
      options" not reading as clickable); one finding traced to a screenshot-coverage gap rather than a
      real defect; one new disclosed risk (RISK-038, the three visually-distinct "back" controls).
- [x] Screenshot capture (23 desktop states, 7 mobile states) — `docs/design/screenshots/advocate-flow-
      simplification/`.
- [x] Commits, and the explicitly-authorized push to `origin/ux/advocate-flow-simplification`.

**Gate (sixth pass): PASS.** Seven commits on the same branch, pushed to
`origin/ux/advocate-flow-simplification`. Not merged, not deployed.

---

## Seventh pass: Product-wide flow simplification (new branch `ux/product-wide-flow-simplification`)

Applied the sixth pass's own clarity/interaction discipline (one question at a time, progressive
disclosure, one primary action, plain language) to every remaining route: Copilot, Prioritize, Access Lab,
Utilization, Validate, Data. Overview, Explore, and Advocate were coherence-reviewed only, not rebuilt. Full
detail: `docs/design/product-wide-flow-simplification-visual-review.md`; research audit:
`docs/design/product-wide-flow-simplification-research.md`.

- [x] Live audit of every route at 1440/1280/1024/768/390/375/320px across initial/selected/loading/
      waking/unavailable/empty/error/long-content/print states, plus review of shared layout, nav, query
      hooks, tabs, tables, maps, charts, empty states, tooltips, responsive behavior, accessibility tests,
      screenshots, and copy.
- [x] Established shared progressive-disclosure primitives: generalized Advocate's own focus step into
      `focus-picker.tsx` (`FocusPicker`), now reused identically by Advocate, Prioritize, and Copilot —
      eliminating three separately-built full scenario-picker grids; added `task-page-header.tsx` and
      `plain-language-empty-state.tsx`.
- [x] Rebuilt Copilot as a guided evidence-explanation flow: one task-choice screen (six real actions
      mapped to real backend actions via `copilot-actions.ts`), place selection (skipped when arriving
      with a place already known), the shared `FocusPicker`, then a result-dominant answer view with
      citations, limitations, and cross-page actions.
- [x] Simplified Prioritize around a concise top-10 ranked-card list (`ranked-area-card.tsx`, backed by a
      real decision-memo fetch for top factors), with priority controls behind "Adjust priorities," the
      full 408-row table behind "View all," and Export as a secondary action, not a tab.
- [x] Simplified Access Lab around a place-first flow: one search question, then travel mode and the
      access summary together as the result, with Resource browser/Resource gaps/Mobile-service scenarios
      as secondary tabs reachable only once a place is chosen. Fixed a real URL-param display-name-loss
      bug found while rebuilding it.
- [x] Simplified Utilization around a 3-card task chooser (Compare facilities / Explore where patients
      come from / See changes over time), each view leading with a computed plain-language takeaway; added
      a dependency-free SVG `trend-bar-chart.tsx` (no charting library).
- [x] Rebuilt Validate and Data as a clear trust center: grouped trust-status vocabulary (Available and
      current / Needs attention / Unavailable) replacing six equal-sized status cards; five simplified
      Validate tabs (merging Uncertainty and Validation into "Checks and uncertainty"); Data page gained
      search/status filters and publisher-primary source labels. Fixed a real duplicate-React-key console
      error on the Data page (two sources sharing one `source_id`).
- [x] Harmonized navigation (nav-item tooltips using the existing `NavItem.description` field), loading/
      waking/error states, and cross-page context handoffs (Explore → Copilot/Access Lab now carry the
      selected tract's real GEOID and display name).
- [x] Full verification gate: frontend lint (`--max-warnings=0`) and `tsc --noEmit` clean; **105/105**
      frontend unit tests; backend/pipeline unchanged this pass (zero files touched — prior **193/193**
      pytest baseline stands); full project-wide Playwright suite (every spec file, not only redesigned
      pages), desktop-chromium + mobile-chromium — **461 passed, 0 failed, 31 skipped** (expected
      project-scoped skips), zero flakes on the final run; axe-core zero serious/critical violations on
      every redesigned page and state; responsive verified at all seven required widths; keyboard-only,
      200% zoom, and `prefers-reduced-motion` verified for all six redesigned pages (18/18); no new
      dependency added.
- [x] Two apparent test flakes root-caused with isolated reproduction, not dismissed: a 429 from Copilot's
      real, deliberate, pre-existing per-IP rate limiter, triggered only by an artificial stress test (not
      the real suite, and the limiter was correctly left untouched); two axe-core `document-title`
      violations that reproduced 0/16 times in isolation (8 repeats each) — a transient timing artifact of
      the full suite under load, not a real defect.
- [x] Six independent blind usability reviews (4 of 6 explicitly nontechnical personas) using the exact
      10-question protocol — `docs/design/product-wide-flow-simplification-visual-review.md` §4. Five
      concrete, high-confidence findings fixed (DEC-089): Copilot's leaked deterministic-mode status line
      and its duplicated bullet-dump/source-list wall of text; Access Lab's leaked internal pipeline-script
      name in an error message, its leaked internal domain-key fragment in scenario titles, and its
      dead-end ZIP-code guidance with no working link. Remaining lower-confidence findings recorded as
      disclosed limitations, not silently dropped (RISK-039).
- [x] Screenshot capture (45 desktop+mobile states) —
      `docs/design/screenshots/product-wide-flow-simplification/`.
- [x] Commits, governance docs, and the explicitly-authorized push to
      `origin/ux/product-wide-flow-simplification`.

**Gate (seventh pass): PASS.**

---

## Cross-cutting acceptance items (apply across phases, tracked here for visibility)

- [ ] No all-null production metric column at any point after Phase 3. **Phase 4 evidence:** `analytics_audits.py` checks resource/workforce columns aren't all-null; all 25 metrics show 100% coverage live.
- [ ] No silent zero-fill or median-imputation of missing/suppressed data at any point. **Phase 4 evidence:** `domain_scores.py`/`scenario_scores.py` produce `NULL` (never 0) below coverage thresholds; audited directly (`below_threshold_domains_have_null_score`, `zero_coverage_scenarios_have_null_score`).
- [ ] No causal-impact language for any heuristic/association/optimization/correlation output, checked continuously via the Phase 9 content lint once it exists, and manually before then. **Phase 4 evidence:** every recommendation/optimization/correlation response carries explicit non-causal framing ("screening score, not a probability," "modeled scenario, not a forecast," "association, not causation") baked into the data model itself, not just documentation.
- [ ] Every geographic identifier remains a string with leading zeros preserved at every boundary, checked continuously starting Phase 2. **Phase 4 evidence:** `analytics.*` tables key on `tract_geoid_2020` (string) throughout; no new geography identifiers introduced.
- [x] Every numeric answer from the copilot originates from a tested analytics tool or read-only query, never freehand model arithmetic. **Phase 4 evidence (early, ahead of Phase 8):** the API layer itself already followed this rule (DEC-030) — every analytics number the API serves is read from a precomputed, tested-pipeline-produced warehouse table, never computed inline in a request handler. **Phase 8 evidence:** Copilot's deterministic mode reuses those same read-only-served evidence objects with zero arithmetic of its own; the optional AI-assisted mode is instructed to only restate figures present in the evidence it's given, and every response is validated post-generation to strip any evidence_id citation it wasn't actually given (DEC-064) — the model drafts prose around numbers, never computes new ones.
