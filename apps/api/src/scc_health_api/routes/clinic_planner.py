"""Mobile-clinic planner API (DEC-093).

Serves the precomputed grid written by `run_clinic_planner_pipeline.py`:
for each priority lens, number of sites and reach distance, which transit
stops the optimizer chose, who is within reach, and how that compares to
simple alternatives. Nothing is solved per request (DEC-022/DEC-051 keep
OR-Tools out of the API); a choice outside the grid is a 422 that lists
the available values.
"""

from __future__ import annotations

import duckdb
from fastapi import APIRouter, Depends, HTTPException, Query

from scc_health_api.db import WarehouseUnavailableError, get_read_only_connection
from scc_health_api.schemas.clinic_planner import (
    PlannerComparison,
    PlannerLens,
    PlannerOptionsResponse,
    PlannerPlanResponse,
    PlannerProvenance,
    PlannerSite,
    PlannerTract,
)
from scc_health_api.settings import Settings, get_settings

router = APIRouter(prefix="/api/v1/clinic-planner", tags=["clinic-planner"])

_UNAVAILABLE_DETAIL = (
    "The mobile clinic planner is not in the data this site is currently using. It will appear "
    "with the next published data release."
)
_REQUIRED_TABLES = (
    "clinic_planner_config",
    "clinic_planner_lenses",
    "clinic_planner_lens_tracts",
    "clinic_planner_candidates",
    "clinic_planner_runs",
    "clinic_planner_sites",
    "clinic_planner_tract_status",
)
# Sources behind the planner: candidate stops and the population that is
# counted. Need scores come from the platform's published scores, which
# have their own citations on the Data page.
_SOURCE_IDS = ["vta_gtfs", "acs_5year_b01003"]


def _require_planner(conn: duckdb.DuckDBPyConnection) -> None:
    rows = conn.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'analytics'"
    ).fetchall()
    present = {r[0] for r in rows}
    if not all(t in present for t in _REQUIRED_TABLES):
        raise HTTPException(status_code=503, detail=_UNAVAILABLE_DETAIL)


def _config(conn: duckdb.DuckDBPyConnection) -> dict[str, str]:
    return {
        k: v
        for k, v in conn.execute(
            "SELECT key, value FROM analytics.clinic_planner_config"
        ).fetchall()
    }


def _provenance(config: dict[str, str]) -> PlannerProvenance:
    return PlannerProvenance(
        planner_version=config["planner_version"],
        built_at=config["built_at"],
        distance_method=config["distance_method"],
        candidate_source=config["candidate_source"],
        candidate_count=int(config["candidate_count"]),
        high_need_definition=config["high_need_definition"],
        population_source=config["population_source"],
        random_draws=int(config["random_draws"]),
        random_seed=int(config["random_seed"]),
        source_ids=_SOURCE_IDS,
        geography="Census tract (2020), Santa Clara County",
        unit="Residents within straight-line reach of a chosen transit stop",
        method=(
            "Maximal covering location model solved with OR-Tools CP-SAT: choose up to N stops "
            "to maximize the population within the reach distance, weighted by the chosen need "
            "score. Precomputed; not solved per request."
        ),
        quality_note=(
            "A modeled planning scenario, not a forecast of visits, savings, or health "
            "outcomes. Reach is straight-line distance from each tract's center point, not "
            "travel time. Candidate sites are existing transit stops, not confirmed clinic "
            "locations. Other site sets can reach almost as many people."
        ),
    )


def _lens_from_row(r: tuple[object, ...]) -> PlannerLens:
    return PlannerLens(
        lens_id=str(r[0]),
        label=str(r[1]),
        description=str(r[2]),
        kind=r[3],  # type: ignore[arg-type]
        n_tracts_scored=int(r[4]),  # type: ignore[call-overload]
        n_tracts_total=int(r[5]),  # type: ignore[call-overload]
    )


def _grid(config: dict[str, str]) -> tuple[list[int], list[float]]:
    ks = [int(x) for x in config["k_sites_grid"].split(",")]
    miles = [float(x) for x in config["distance_miles_grid"].split(",")]
    return ks, miles


@router.get("/options", response_model=PlannerOptionsResponse)
def planner_options(settings: Settings = Depends(get_settings)) -> PlannerOptionsResponse:
    """What can be chosen, and what the planner is built from."""
    try:
        with get_read_only_connection(settings) as (conn, data_mode):
            _require_planner(conn)
            config = _config(conn)
            lens_rows = conn.execute(
                "SELECT lens_id, label, description, kind, n_tracts_scored, n_tracts_total "
                "FROM analytics.clinic_planner_lenses "
                "ORDER BY CASE kind WHEN 'domain' THEN 0 ELSE 1 END, label"
            ).fetchall()
    except WarehouseUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    ks, miles = _grid(config)
    lenses = [_lens_from_row(r) for r in lens_rows]
    return PlannerOptionsResponse(
        data_mode=data_mode,
        lenses=lenses,
        site_counts=ks,
        distances_miles=miles,
        default_lens=lenses[0].lens_id,
        default_sites=5 if 5 in ks else ks[0],
        default_miles=2.0 if 2.0 in miles else miles[0],
        provenance=_provenance(config),
    )


@router.get("/plan", response_model=PlannerPlanResponse)
def planner_plan(
    lens: str = Query(description="Priority lens id from /options."),
    sites: int = Query(description="Number of clinic stops, from /options."),
    miles: float = Query(description="Reach distance in miles, from /options."),
    settings: Settings = Depends(get_settings),
) -> PlannerPlanResponse:
    """One precomputed plan: chosen stops, who is within reach, comparisons."""
    try:
        with get_read_only_connection(settings) as (conn, data_mode):
            _require_planner(conn)
            config = _config(conn)
            ks, distances = _grid(config)
            lens_row = conn.execute(
                "SELECT lens_id, label, description, kind, n_tracts_scored, n_tracts_total "
                "FROM analytics.clinic_planner_lenses WHERE lens_id = ?",
                [lens],
            ).fetchone()
            if lens_row is None:
                known = [
                    r[0]
                    for r in conn.execute(
                        "SELECT lens_id FROM analytics.clinic_planner_lenses"
                    ).fetchall()
                ]
                raise HTTPException(
                    status_code=422,
                    detail=f"Unknown priority lens '{lens}'. Choose one of: {', '.join(known)}.",
                )
            if sites not in ks:
                raise HTTPException(
                    status_code=422,
                    detail=(
                        f"{sites} stops is not precomputed. "
                        f"Choose one of: {', '.join(map(str, ks))}."
                    ),
                )
            distance = next((d for d in distances if abs(d - miles) < 1e-9), None)
            if distance is None:
                raise HTTPException(
                    status_code=422,
                    detail=(
                        f"{miles:g} miles is not precomputed. "
                        f"Choose one of: {', '.join(f'{d:g}' for d in distances)}."
                    ),
                )

            run = conn.execute(
                "SELECT run_id, status, population_reached, total_population, "
                "high_need_population_reached, total_high_need_population, "
                "high_need_tracts_reached, high_need_tracts_total, random_mean_high_need_reached, "
                "random_p90_high_need_reached, share_of_random_draws_beaten, "
                "busiest_stops_high_need_reached, population_first_high_need_reached, "
                "population_first_population_reached FROM analytics.clinic_planner_runs "
                "WHERE lens_id = ? AND k_sites = ? AND distance_miles = ?",
                [lens, sites, distance],
            ).fetchone()
            if run is None:
                raise HTTPException(status_code=404, detail="That combination was not computed.")
            run_id = run[0]
            site_rows = conn.execute(
                """
                SELECT s.visit_order, s.site_id, c.site_name, c.lat, c.lon,
                       c.weekday_trips_serving_stop,
                       s.unique_population_reached, s.unique_high_need_population_reached,
                       (SELECT p.name FROM geo.tract_place_assignment a
                        JOIN geo.places p USING (place_geoid)
                        JOIN analytics.clinic_planner_tract_status ts
                          ON ts.tract_geoid_2020 = a.tract_geoid_2020
                        WHERE ts.run_id = s.run_id AND ts.nearest_site_id = s.site_id
                        GROUP BY p.name ORDER BY COUNT(*) DESC, p.name LIMIT 1) AS place
                FROM analytics.clinic_planner_sites s
                JOIN analytics.clinic_planner_candidates c USING (site_id)
                WHERE s.run_id = ? ORDER BY s.visit_order
                """,
                [run_id],
            ).fetchall()
            tract_rows = conn.execute(
                """
                SELECT t.tract_geoid_2020, t.name_long, p.name, pop.estimate,
                       l.need_score, l.need_rank,
                       l.is_high_need, ts.within_reach, ts.nearest_site_id, c.site_name,
                       ts.nearest_site_miles
                FROM analytics.clinic_planner_tract_status ts
                JOIN geo.tracts t ON t.tract_geoid_2020 = ts.tract_geoid_2020
                JOIN analytics.clinic_planner_lens_tracts l
                  ON l.tract_geoid_2020 = ts.tract_geoid_2020 AND l.lens_id = ?
                LEFT JOIN geo.tract_place_assignment a ON a.tract_geoid_2020 = ts.tract_geoid_2020
                LEFT JOIN geo.places p ON p.place_geoid = a.place_geoid
                LEFT JOIN social.acs_observations pop
                  ON pop.tract_geoid_2020 = ts.tract_geoid_2020 AND pop.variable_id = 'B01003_E001'
                LEFT JOIN analytics.clinic_planner_candidates c ON c.site_id = ts.nearest_site_id
                WHERE ts.run_id = ?
                ORDER BY l.need_rank NULLS LAST, t.tract_geoid_2020
                """,
                [lens, run_id],
            ).fetchall()
            assumptions = _assumptions(config, int(run[7]), distance)
    except WarehouseUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    return PlannerPlanResponse(
        data_mode=data_mode,
        run_id=str(run_id),
        lens=_lens_from_row(lens_row),
        k_sites=sites,
        distance_miles=distance,
        status=str(run[1]),
        population_reached=float(run[2]),
        total_population=float(run[3]),
        high_need_population_reached=float(run[4]),
        total_high_need_population=float(run[5]),
        high_need_tracts_reached=int(run[6]),
        high_need_tracts_total=int(run[7]),
        sites=[
            PlannerSite(
                visit_order=int(r[0]),
                site_id=str(r[1]),
                name=str(r[2]),
                lat=float(r[3]),
                lon=float(r[4]),
                weekday_trips=int(r[5]),
                unique_population_reached=float(r[6]),
                unique_high_need_population_reached=float(r[7]),
                nearest_place=r[8] if r[8] is None else str(r[8]),
            )
            for r in site_rows
        ],
        comparison=PlannerComparison(
            random_mean_high_need_reached=float(run[8]),
            random_p90_high_need_reached=float(run[9]),
            share_of_random_draws_beaten=float(run[10]),
            busiest_stops_high_need_reached=float(run[11]),
            population_first_high_need_reached=float(run[12]),
            population_first_population_reached=float(run[13]),
        ),
        tracts=[
            PlannerTract(
                tract_geoid_2020=str(r[0]),
                name=str(r[1]),
                place=None if r[2] is None else str(r[2]),
                population=None if r[3] is None else float(r[3]),
                need_score=None if r[4] is None else float(r[4]),
                need_rank=None if r[5] is None else int(r[5]),
                is_high_need=bool(r[6]),
                within_reach=bool(r[7]),
                nearest_site_id=None if r[8] is None else str(r[8]),
                nearest_site_name=None if r[9] is None else str(r[9]),
                nearest_site_miles=None if r[10] is None else float(r[10]),
            )
            for r in tract_rows
        ],
        assumptions=assumptions,
        provenance=_provenance(config),
    )


def _assumptions(config: dict[str, str], n_high_need_tracts: int, miles: float) -> list[str]:
    return [
        "This is a modeled planning scenario, not a decided plan, a real deployment, or a forecast "
        "of visits, savings, or health outcomes.",
        f"Candidate sites are {config['candidate_count']} existing VTA transit stops "
        "(the busiest by weekday trips), not confirmed or available clinic locations.",
        f"A community counts as within reach when its center point is within {miles:g} "
        "straight-line "
        "miles of a chosen stop. That is a screening estimate, not travel time, and people in the "
        "same tract can be nearer or farther than the center point.",
        f"High-need means {config['high_need_definition']} ({n_high_need_tracts} tracts).",
        "Residents are counted once even when two chosen stops both reach them.",
        "The model weights every resident by their neighborhood's need score, so higher-need "
        "neighborhoods count more but everyone counts. It can therefore choose a stop mainly "
        "because it reaches many residents with moderate need.",
        "Other combinations of stops can reach nearly as many people. The model returns one best "
        "set; it does not rule out equally good alternatives.",
        "Need scores come from the platform's published scores and carry their own data-quality "
        "notes. The model does not account for clinic capacity, hours, staffing, or cost.",
    ]
