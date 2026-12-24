"""Hand-checkable tests for the precomputed clinic planner."""

from __future__ import annotations

import duckdb
import pytest
from scc_health_pipeline.optimization.candidate_stops import fetch_candidate_stop_rows
from scc_health_pipeline.optimization.clinic_planner import (
    CellResult,
    coverage_sets,
    evaluate_selection,
    high_need_tracts,
    nearest_selected_site,
    order_sites_by_contribution,
    random_baseline,
    solve_cell,
    solve_population_first,
    unique_contributions,
)
from scc_health_pipeline.optimization.location_allocation import (
    CandidateSite,
    DemandPoint,
    run_maximal_covering_location,
)

# Three well-separated neighborhoods. A and B are close to one candidate
# site each; C sits between none and is only reached by site C.
SITES = [
    CandidateSite("sa", "Site A", 37.30, -121.90),
    CandidateSite("sb", "Site B", 37.50, -121.90),
    CandidateSite("sc", "Site C", 37.70, -121.90),
]
DEMAND = [
    DemandPoint("t1", 37.301, -121.900, population=1000.0, need_weight=0.2),
    DemandPoint("t2", 37.302, -121.900, population=500.0, need_weight=0.9),
    DemandPoint("t3", 37.501, -121.900, population=800.0, need_weight=0.95),
    DemandPoint("t4", 37.701, -121.900, population=2000.0, need_weight=0.1),
]


def test_high_need_matches_the_existing_optimizer_definition() -> None:
    result = run_maximal_covering_location(
        SITES, DEMAND, k_sites=3, distance_threshold_miles=1.0, deterministic=True
    )
    ours = high_need_tracts(DEMAND)
    assert sum(d.population for d in DEMAND if d.tract_geoid_2020 in ours) == pytest.approx(
        result.total_high_need_population
    )


def test_evaluate_selection_counts_each_resident_once() -> None:
    by_site = coverage_sets(SITES, DEMAND, 1.0)
    high = {i for i, d in enumerate(DEMAND) if d.tract_geoid_2020 in high_need_tracts(DEMAND)}
    pop, hn = evaluate_selection([0, 1], by_site, DEMAND, high)
    assert pop == pytest.approx(1000 + 500 + 800)
    # only the top quartile of need (t3, 0.95) counts as high-need
    assert hn == pytest.approx(800)
    # Choosing the same site twice cannot double count.
    assert evaluate_selection([0, 0], by_site, DEMAND, high)[0] == pytest.approx(1500)


def test_order_puts_the_highest_need_reach_first_and_is_stable() -> None:
    by_site = coverage_sets(SITES, DEMAND, 1.0)
    high = {i for i, d in enumerate(DEMAND) if d.tract_geoid_2020 in high_need_tracts(DEMAND)}
    ordered = order_sites_by_contribution([0, 1, 2], by_site, DEMAND, high)
    assert ordered[0] == 1  # site B reaches 800 high-need; A reaches 500
    assert ordered == order_sites_by_contribution([2, 1, 0], by_site, DEMAND, high)


def test_unique_contribution_excludes_residents_two_sites_reach() -> None:
    sites = [CandidateSite("s1", "S1", 37.30, -121.90), CandidateSite("s2", "S2", 37.31, -121.90)]
    demand = [
        DemandPoint("both", 37.305, -121.90, 100.0, 0.5),
        DemandPoint("only1", 37.30, -121.90, 40.0, 0.5),
    ]
    by_site = coverage_sets(sites, demand, 0.4)
    up, _ = unique_contributions([0, 1], by_site, demand, set())
    assert up[0] + up[1] <= 140.0
    assert up[0] == pytest.approx(40.0) and up[1] == pytest.approx(0.0)


def test_random_baseline_is_seeded_and_bounded() -> None:
    by_site = coverage_sets(SITES, DEMAND, 1.0)
    high = {i for i, d in enumerate(DEMAND) if d.tract_geoid_2020 in high_need_tracts(DEMAND)}
    first = random_baseline(1, 3, by_site, DEMAND, high, optimizer_high_need=800.0, draws=200)
    again = random_baseline(1, 3, by_site, DEMAND, high, optimizer_high_need=800.0, draws=200)
    assert first == again
    mean, p90, beaten = first
    assert 0.0 <= mean <= p90 <= 1300.0
    assert 0.0 <= beaten <= 1.0
    # The best single site (800) is never beaten, only matched or exceeded.
    assert beaten < 1.0


def test_solve_cell_picks_need_weighted_sites_and_reports_comparisons() -> None:
    by_site = coverage_sets(SITES, DEMAND, 1.0)
    pf = solve_population_first(1, 1.0, SITES, DEMAND)
    cell = solve_cell("lens", 1, 1.0, SITES, DEMAND, by_site, pf)
    assert isinstance(cell, CellResult)
    assert cell.status == "OPTIMAL"
    # need-weighted: site B (0.95*800=760) beats A (0.2*1000+0.9*500=650) and C (0.1*2000=200)
    assert cell.selected_site_ids == ["sb"]
    # a need-blind plan would pick C (2000 people) and miss every high-need tract
    assert cell.population_first_population_covered == pytest.approx(2000.0)
    assert cell.population_first_high_need_covered == pytest.approx(0.0)
    assert cell.high_need_population_covered == pytest.approx(800.0)
    assert cell.covered_tracts == {"t3"}
    assert cell.nearest_selected["t3"][0] == "sb"


def test_solve_cell_is_deterministic() -> None:
    by_site = coverage_sets(SITES, DEMAND, 1.0)
    pf = solve_population_first(2, 1.0, SITES, DEMAND)
    a = solve_cell("lens", 2, 1.0, SITES, DEMAND, by_site, pf)
    b = solve_cell("lens", 2, 1.0, SITES, DEMAND, by_site, pf)
    assert a.selected_site_ids == b.selected_site_ids
    assert a.objective_value == b.objective_value


def test_more_sites_never_reach_fewer_people() -> None:
    by_site = coverage_sets(SITES, DEMAND, 1.0)
    reached = []
    for k in (1, 2, 3):
        pf = solve_population_first(k, 1.0, SITES, DEMAND)
        reached.append(solve_cell("lens", k, 1.0, SITES, DEMAND, by_site, pf).population_covered)
    assert reached == sorted(reached)


def test_nearest_selected_site_reports_closest_stop() -> None:
    near = nearest_selected_site(DEMAND, SITES, [0, 2])
    assert near["t1"][0] == "sa"
    assert near["t4"][0] == "sc"
    assert near["t1"][1] < 0.2
    assert nearest_selected_site(DEMAND, SITES, []) == {}


def _stops_db(trips: list[int]) -> duckdb.DuckDBPyConnection:
    conn = duckdb.connect(":memory:")
    conn.execute("CREATE SCHEMA resources")
    conn.execute(
        "CREATE TABLE resources.transit_stop_frequency_summary "
        "(stop_id VARCHAR, stop_name VARCHAR, stop_lat DOUBLE, stop_lon DOUBLE, "
        "distinct_trips_serving_stop UINTEGER)"
    )
    for i, t in enumerate(trips):
        conn.execute(
            "INSERT INTO resources.transit_stop_frequency_summary VALUES (?, ?, 37.0, -121.0, ?)",
            [f"s{i:02d}", f"Stop {i}", t],
        )
    return conn


def test_candidate_pool_includes_every_stop_tied_at_the_cutoff() -> None:
    # 10 stops, cutoff at 5: ranks 4,5,6,7 all have 100 trips.
    conn = _stops_db([500, 400, 300, 100, 100, 100, 100, 50, 40, 30])
    rows = fetch_candidate_stop_rows(conn, 5)
    assert [r[0] for r in rows] == ["s00", "s01", "s02", "s03", "s04", "s05", "s06"]


def test_candidate_pool_is_exact_when_no_tie_and_stable_order() -> None:
    conn = _stops_db([9, 8, 7, 6, 5, 4, 3])
    assert [r[0] for r in fetch_candidate_stop_rows(conn, 3)] == ["s00", "s01", "s02"]
    assert fetch_candidate_stop_rows(conn, 3) == fetch_candidate_stop_rows(conn, 3)
