"""Precompute the mobile-clinic planning grid into the warehouse.

Runs after `run_analytics_pipeline.py` (needs its domain and scenario
scores). Solves every (priority lens x number of sites x reach distance)
combination in `optimization/clinic_planner.py` and writes six tables:

  analytics.clinic_planner_config        one row per setting that shaped the run
  analytics.clinic_planner_lenses        the priority lenses a reader can choose
  analytics.clinic_planner_lens_tracts   every tract's need score under each lens
  analytics.clinic_planner_candidates    the candidate stops (real VTA GTFS stops)
  analytics.clinic_planner_runs          one row per grid cell, with comparisons
  analytics.clinic_planner_sites         the chosen stops for each cell, in order
  analytics.clinic_planner_tract_status  per cell: is each tract within reach

Usage:
  uv run --package scc-health-pipeline python -m scc_health_pipeline.run_clinic_planner_pipeline
  ... --warehouse /path/to/scc_health.duckdb   (add the grid to another copy)

Nothing here is a forecast of health outcomes. See DEC-093.
"""

from __future__ import annotations

import argparse
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb
import polars as pl
import yaml

from scc_health_pipeline.optimization.candidate_stops import fetch_candidate_stop_rows
from scc_health_pipeline.optimization.clinic_planner import (
    GRID_K_SITES,
    GRID_MILES,
    HIGH_NEED_PERCENTILE,
    PLANNER_VERSION,
    RANDOM_DRAWS,
    RANDOM_SEED,
    CellResult,
    Lens,
    coverage_sets,
    high_need_tracts,
    solve_cell,
    solve_population_first,
)
from scc_health_pipeline.optimization.location_allocation import CandidateSite, DemandPoint
from scc_health_pipeline.routing.straight_line import METHOD_LABEL

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_WAREHOUSE_PATH = REPO_ROOT / "warehouse" / "scc_health.duckdb"
SCENARIOS_CONFIG_PATH = REPO_ROOT / "config" / "scenarios.yml"

# Same candidate pool as the six existing scenarios, so the grid's
# "5 sites, 2 miles, health burden" cell reproduces the stored baseline.
TOP_TRANSIT_STOP_CANDIDATES = 50

HEALTH_BURDEN_LENS = Lens(
    lens_id="health_burden",
    label="Overall health burden",
    description="Chronic disease, mental health, and health-risk measures from CDC PLACES.",
    kind="domain",
)


def load_scenario_lenses(path: Path = SCENARIOS_CONFIG_PATH) -> list[Lens]:
    config = yaml.safe_load(path.read_text())
    return [
        Lens(
            lens_id=str(s["scenario_id"]),
            label=str(s["label"]),
            description=str(s["description"]),
            kind="scenario",
        )
        for s in config["scenarios"]
    ]


def _write_table(conn: duckdb.DuckDBPyConnection, table: str, rows: list[dict[str, Any]]) -> None:
    df = pl.DataFrame(rows, infer_schema_length=None)
    conn.execute(f"DROP TABLE IF EXISTS analytics.{table}")
    conn.register("_tmp_df", df)
    conn.execute(f"CREATE TABLE analytics.{table} AS SELECT * FROM _tmp_df")
    conn.unregister("_tmp_df")
    count = conn.execute(f"SELECT COUNT(*) FROM analytics.{table}").fetchone()
    print(f"  loaded analytics.{table}: {count[0] if count else 0} rows")


def run_id_for(lens_id: str, k: int, miles: float) -> str:
    return f"{lens_id}__k{k}__mi{miles:g}"


def _load_inputs(
    conn: duckdb.DuckDBPyConnection,
) -> tuple[list[CandidateSite], dict[str, int], list[tuple[str, float, float]]]:
    stop_rows = fetch_candidate_stop_rows(conn, TOP_TRANSIT_STOP_CANDIDATES)
    sites = [CandidateSite(sid, name, lat, lon) for sid, name, lat, lon, _trips in stop_rows]
    trips = {sid: t for sid, _n, _la, _lo, t in stop_rows}
    tract_points = [
        (str(t), float(lat), float(lon))
        for t, lat, lon in conn.execute(
            "SELECT tract_geoid_2020, internal_point_lat, internal_point_lon FROM geo.tracts "
            "ORDER BY tract_geoid_2020"
        ).fetchall()
    ]
    return sites, trips, tract_points


def build_lens_scores(
    conn: duckdb.DuckDBPyConnection, lenses: list[Lens]
) -> dict[str, dict[str, float]]:
    """Need score (0-100) per tract for every lens, straight from the
    scores the rest of the platform already publishes. A tract with no
    score under a lens gets none here; `need_weight` treats it as 0, the
    same convention the existing scenarios use, and the lens table
    reports how many tracts that affects."""
    out: dict[str, dict[str, float]] = {}
    for lens in lenses:
        if lens.kind == "domain":
            rows = conn.execute(
                "SELECT tract_geoid_2020, score FROM analytics.domain_scores "
                "WHERE domain = ? AND score IS NOT NULL",
                [lens.lens_id],
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT tract_geoid_2020, score FROM analytics.scenario_scores "
                "WHERE scenario_id = ? AND score IS NOT NULL",
                [lens.lens_id],
            ).fetchall()
        out[lens.lens_id] = {str(t): float(s) for t, s in rows}
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--warehouse", type=Path, default=DEFAULT_WAREHOUSE_PATH)
    args = parser.parse_args(argv)
    warehouse: Path = args.warehouse
    if not warehouse.exists():
        print(
            f"{warehouse} does not exist -- run `make data` through run_analytics_pipeline first."
        )
        return 1

    conn = duckdb.connect(str(warehouse), read_only=False)
    conn.execute("CREATE SCHEMA IF NOT EXISTS analytics")

    lenses = [HEALTH_BURDEN_LENS, *load_scenario_lenses()]
    sites, trips, tract_points = _load_inputs(conn)
    population = {
        str(t): float(v)
        for t, v in conn.execute(
            "SELECT tract_geoid_2020, estimate FROM social.acs_observations "
            "WHERE variable_id = 'B01003_E001'"
        ).fetchall()
    }
    scores_by_lens = build_lens_scores(conn, lenses)
    if not sites or not tract_points or not population:
        print("Missing transit stops, tracts, or population -- cannot build the planner.")
        return 1

    def demand_for(lens_id: str) -> list[DemandPoint]:
        scores = scores_by_lens[lens_id]
        return [
            DemandPoint(
                tract_geoid_2020=t,
                lat=lat,
                lon=lon,
                population=population.get(t, 0.0),
                need_weight=scores.get(t, 0.0) / 100.0,
            )
            for t, lat, lon in tract_points
        ]

    base_demand = demand_for(lenses[0].lens_id)  # geometry/population only
    started = time.monotonic()
    run_rows: list[dict[str, Any]] = []
    site_rows: list[dict[str, Any]] = []
    status_rows: list[dict[str, Any]] = []
    site_by_id = {s.site_id: s for s in sites}
    n_cells = len(lenses) * len(GRID_K_SITES) * len(GRID_MILES)
    done = 0

    for miles in GRID_MILES:
        by_site = coverage_sets(sites, base_demand, miles)
        for k in GRID_K_SITES:
            pop_first = solve_population_first(k, miles, sites, base_demand)
            for lens in lenses:
                cell = solve_cell(
                    lens.lens_id, k, miles, sites, demand_for(lens.lens_id), by_site, pop_first
                )
                rid = run_id_for(lens.lens_id, k, miles)
                run_rows.append(_run_row(rid, cell))
                for order, sid in enumerate(cell.site_order, start=1):
                    site_rows.append(
                        {
                            "run_id": rid,
                            "site_id": sid,
                            "visit_order": order,
                            "unique_population_reached": cell.site_unique_population[sid],
                            "unique_high_need_population_reached": cell.site_unique_high_need[sid],
                        }
                    )
                if cell.status in ("OPTIMAL", "FEASIBLE"):
                    for t, _lat, _lon in tract_points:
                        near_id, near_mi = cell.nearest_selected[t]
                        status_rows.append(
                            {
                                "run_id": rid,
                                "tract_geoid_2020": t,
                                "within_reach": t in cell.covered_tracts,
                                "nearest_site_id": near_id,
                                "nearest_site_miles": near_mi,
                            }
                        )
                done += 1
            print(
                f"  {miles:g} mi, k={k}: solved {len(lenses)} lenses "
                f"({done}/{n_cells} cells, {time.monotonic() - started:.0f}s)"
            )

    now = datetime.now(UTC).isoformat()
    print("Writing planner tables...")
    _write_table(
        conn,
        "clinic_planner_config",
        [
            {"key": "planner_version", "value": PLANNER_VERSION},
            {"key": "built_at", "value": now},
            {"key": "distance_method", "value": METHOD_LABEL},
            {
                "key": "candidate_source",
                "value": (
                    "VTA GTFS transit stops: the 50 busiest by weekday trips, "
                    "plus any tied with the 50th"
                ),
            },
            {"key": "candidate_count", "value": str(len(sites))},
            {
                "key": "high_need_definition",
                "value": (
                    f"top quartile (>= {HIGH_NEED_PERCENTILE:g}th percentile) "
                    "of the chosen lens's score"
                ),
            },
            {"key": "random_draws", "value": str(RANDOM_DRAWS)},
            {"key": "random_seed", "value": str(RANDOM_SEED)},
            {"key": "k_sites_grid", "value": ",".join(str(k) for k in GRID_K_SITES)},
            {"key": "distance_miles_grid", "value": ",".join(f"{m:g}" for m in GRID_MILES)},
            {"key": "population_source", "value": "ACS 5-year B01003 total population, tract"},
        ],
    )
    _write_table(
        conn,
        "clinic_planner_lenses",
        [
            {
                "lens_id": ln.lens_id,
                "label": ln.label,
                "description": ln.description,
                "kind": ln.kind,
                "n_tracts_scored": len(scores_by_lens[ln.lens_id]),
                "n_tracts_total": len(tract_points),
            }
            for ln in lenses
        ],
    )
    lens_tract_rows = []
    for ln in lenses:
        scores = scores_by_lens[ln.lens_id]
        ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
        rank_of = {t: i + 1 for i, (t, _) in enumerate(ranked)}
        high = high_need_tracts(demand_for(ln.lens_id))
        for t, _lat, _lon in tract_points:
            lens_tract_rows.append(
                {
                    "lens_id": ln.lens_id,
                    "tract_geoid_2020": t,
                    "need_score": scores.get(t),
                    "need_rank": rank_of.get(t),
                    "is_high_need": t in high,
                }
            )
    _write_table(conn, "clinic_planner_lens_tracts", lens_tract_rows)
    _write_table(
        conn,
        "clinic_planner_candidates",
        [
            {
                "site_id": s.site_id,
                "site_name": s.label,
                "lat": s.lat,
                "lon": s.lon,
                "weekday_trips_serving_stop": trips[s.site_id],
                "site_type": s.site_type,
            }
            for s in site_by_id.values()
        ],
    )
    _write_table(conn, "clinic_planner_runs", run_rows)
    _write_table(conn, "clinic_planner_sites", site_rows)
    _write_table(conn, "clinic_planner_tract_status", status_rows)
    conn.close()
    print(f"Clinic planner complete: {len(run_rows)} cells in {time.monotonic() - started:.0f}s.")
    return 0


def _run_row(run_id: str, c: CellResult) -> dict[str, Any]:
    solved = c.status in ("OPTIMAL", "FEASIBLE")
    return {
        "run_id": run_id,
        "lens_id": c.lens_id,
        "k_sites": c.k_sites,
        "distance_miles": c.distance_miles,
        "status": c.status,
        "objective_value": c.objective_value,
        "total_population": c.total_population,
        "total_high_need_population": c.total_high_need_population,
        "population_reached": c.population_covered if solved else None,
        "high_need_population_reached": c.high_need_population_covered if solved else None,
        "high_need_tracts_total": len(c.high_need_tracts),
        "high_need_tracts_reached": len(c.high_need_tracts & c.covered_tracts) if solved else None,
        "random_mean_high_need_reached": c.random_mean_high_need_covered if solved else None,
        "random_p90_high_need_reached": c.random_p90_high_need_covered if solved else None,
        "share_of_random_draws_beaten": c.share_of_random_draws_beaten if solved else None,
        "busiest_stops_high_need_reached": c.busiest_stops_high_need_covered if solved else None,
        "population_first_high_need_reached": c.population_first_high_need_covered,
        "population_first_population_reached": c.population_first_population_covered,
        "selected_site_ids": ";".join(c.selected_site_ids),
    }


if __name__ == "__main__":
    sys.exit(main())
